"""Embeddings and incremental clustering of articles into stories."""

import hashlib
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import numpy as np
from sqlalchemy import select, true, update
from sqlalchemy.orm import Session, defer

from now.models import EMBEDDING_DIM, Article, Story

log = logging.getLogger("now.cluster")
MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"


class Embedder(Protocol):
    def encode(self, texts: list[str]) -> np.ndarray: ...


class HashingEmbedder:
    """Offline, language-agnostic character-trigram hashing. NOT cross-lingual:
    used for tests and as a fallback; production uses the multilingual model."""

    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), EMBEDDING_DIM), dtype=np.float32)
        for i, text in enumerate(texts):
            t = f" {' '.join(text.lower().split())} "
            for j in range(len(t) - 2):
                h = int.from_bytes(
                    hashlib.blake2b(t[j : j + 3].encode(), digest_size=4).digest(), "big"
                )
                out[i, h % EMBEDDING_DIM] += 1.0
            norm = np.linalg.norm(out[i])
            if norm > 0:
                out[i] /= norm
        return out


class SentenceTransformerEmbedder:
    def __init__(self) -> None:
        from sentence_transformers import SentenceTransformer

        # a commit hash pins the model: the head revision on the hub can change under a running worker
        self._model = SentenceTransformer(
            MODEL_NAME, revision=os.environ.get("NOW_EMBEDDER_REVISION") or None
        )

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self._model.encode(texts, normalize_embeddings=True), dtype=np.float32)


_cache: dict[str, Embedder] = {}


def get_embedder(name: str | None = None) -> Embedder:
    name = name or os.environ.get("NOW_EMBEDDER", "minilm")
    if name not in _cache:
        _cache[name] = HashingEmbedder() if name == "hash" else SentenceTransformerEmbedder()
    return _cache[name]


def embed(texts: list[str]) -> np.ndarray:
    return get_embedder().encode(texts)


def embed_pending(session: Session, store: dict[int, np.ndarray] | None = None) -> int:
    """Embed the articles that have no vector. `store`, when given, receives id -> vector of what
    was written, so the clustering of the same run does not download it again (Task 30)."""
    rows = session.scalars(
        select(Article).options(defer(Article.embedding)).where(Article.embedding.is_(None))
    ).all()
    if not rows:
        return 0
    vecs = embed([f"{a.title}. {a.extract}" for a in rows])
    for art, vec in zip(rows, vecs, strict=True):
        art.embedding = vec
        if store is not None:
            store[art.id] = np.asarray(vec, dtype=np.float32)
    session.commit()
    return len(rows)


def assign_story(
    session: Session, article_id: int, threshold: float = 0.78, window_hours: int = 72
) -> int:
    art = session.get(Article, article_id)
    if art is None or art.embedding is None:
        raise ValueError(f"article {article_id} missing or not embedded")
    if art.story_id is not None:
        return art.story_id
    vec = np.asarray(art.embedding, dtype=np.float32)
    cutoff = art.published_at - timedelta(hours=window_hours)
    best = session.execute(
        select(Story, (1 - Story.centroid.cosine_distance(vec)).label("sim"))
        .where(
            Story.last_published_at >= cutoff,
            Story.last_published_at <= art.published_at + timedelta(hours=window_hours),
        )
        .order_by(Story.centroid.cosine_distance(vec))
        .limit(1)
    ).first()
    if best is not None and float(best.sim) >= threshold:
        story: Story = best.Story
        n = story.article_count
        centroid = (np.asarray(story.centroid, dtype=np.float32) * n + vec) / (n + 1)
        norm = np.linalg.norm(centroid)
        story.centroid = centroid / norm if norm > 0 else centroid
        story.article_count = n + 1
    else:
        story = Story(centroid=vec, article_count=1, first_published_at=art.published_at)
        session.add(story)
        session.flush()
    if story.first_published_at is None or art.published_at <= story.first_published_at:
        story.first_published_at = art.published_at
        story.primary_article_id = art.id
    elif story.primary_article_id is None:
        story.primary_article_id = art.id
    if story.last_published_at is None or art.published_at > story.last_published_at:
        story.last_published_at = art.published_at
    art.story_id = story.id
    session.commit()
    return story.id


CLUSTER_PROGRESS_EVERY = 250
CLUSTER_CHUNK = 500
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_NEVER = np.iinfo(np.int64).min  # a story with no date: outside every window


def _micros(when: datetime) -> int:
    return (when - _EPOCH) // timedelta(microseconds=1)


@dataclass
class _Cluster:
    """A story held in memory while a batch of articles is assigned. `raw` is the stored
    centroid (what the update formula averages); the matrix row is its unit-length copy."""

    id: int | None
    raw: np.ndarray
    count: int
    first: datetime | None
    last: datetime | None
    primary: int | None
    dirty: bool = False


class _Index:
    """Stories of the window as one matrix, so the nearest one is a single product instead of a
    database query per article."""

    def __init__(self, capacity: int) -> None:
        self.units = np.zeros((max(capacity, 1), EMBEDDING_DIM), dtype=np.float32)
        self.lasts = np.full(max(capacity, 1), _NEVER, dtype=np.int64)
        self.clusters: list[_Cluster] = []

    def add(self, cl: _Cluster) -> int:
        k = len(self.clusters)
        self.clusters.append(cl)
        self.refresh(k)
        return k

    def refresh(self, k: int) -> None:
        if k >= len(self.units):  # the index grows with the stories it is given
            size = max(k + 1, 2 * len(self.units))
            units = np.zeros((size, EMBEDDING_DIM), dtype=np.float32)
            units[: len(self.units)] = self.units
            lasts = np.full(size, _NEVER, dtype=np.int64)
            lasts[: len(self.lasts)] = self.lasts
            self.units, self.lasts = units, lasts
        cl = self.clusters[k]
        norm = float(np.linalg.norm(cl.raw))
        self.units[k] = cl.raw / norm if norm > 0 else cl.raw
        self.lasts[k] = _micros(cl.last) if cl.last is not None else _NEVER

    def nearest(self, query: np.ndarray, lo: int, hi: int) -> tuple[int, float] | None:
        """Index and cosine similarity of the closest story whose last article lies in [lo, hi]."""
        n = len(self.clusters)
        if n == 0:
            return None
        inside = (self.lasts[:n] >= lo) & (self.lasts[:n] <= hi)
        if not inside.any():
            return None
        sims = np.where(inside, self.units[:n] @ query, -np.inf)
        k = int(np.argmax(sims))
        return k, float(sims[k])


def _write_back(
    session: Session, index: _Index, placed: list[tuple[int, int]]
) -> dict[int, np.ndarray]:
    """Persist the chunk in a few statements: new stories, changed stories, and the articles'
    story ids; one commit. `placed` is (article id, position of its story in the index). Returns
    the stories written (id and centroid): the topics stage classifies from these instead of
    reading them back from the database."""
    fresh = [cl for cl in index.clusters if cl.id is None]
    objs = [
        Story(
            centroid=cl.raw,
            article_count=cl.count,
            first_published_at=cl.first,
            last_published_at=cl.last,
            primary_article_id=cl.primary,
        )
        for cl in fresh
    ]
    session.add_all(objs)
    session.flush()  # gives the new stories their ids
    written: dict[int, np.ndarray] = {}
    for cl, obj in zip(fresh, objs, strict=True):
        cl.id = obj.id
        cl.dirty = False
        written[obj.id] = cl.raw
    changed = [
        {
            "id": cl.id,
            "centroid": cl.raw,
            "article_count": cl.count,
            "first_published_at": cl.first,
            "last_published_at": cl.last,
            "primary_article_id": cl.primary,
        }
        for cl in index.clusters
        if cl.dirty
    ]
    for cl in index.clusters:
        if cl.dirty and cl.id is not None:
            written[cl.id] = cl.raw
    if changed:
        session.execute(update(Story), changed)
    if placed:
        session.execute(
            update(Article),
            [{"id": a, "story_id": index.clusters[k].id} for a, k in placed],
        )
    for cl in index.clusters:
        cl.dirty = False
    session.commit()
    return written


_SIM_SLACK = 1e-4  # candidates a hair below the threshold cost nothing and absorb float noise


def _candidate_stories(
    session: Session, chunk: list[int], margin: timedelta, threshold: float
) -> list[Any]:
    """The stories that can take an article of the chunk, read from the database: for each article
    every story whose last article lies within `margin` of its date and whose cosine similarity to
    it reaches the threshold, each story once. A story below the threshold for an article cannot
    take it during the chunk either, unless an article of the chunk moved it, and then it is
    already in the index; every story the chunk's articles could join is therefore either here or
    in the index, and the choice is the one the per-article rule makes. Reading the whole window
    each cycle (tens of thousands of 384-float centroids) was most of the data the worker took from
    Neon (Task 29); keeping only the single nearest story per article lost the second nearest when
    an earlier article of the chunk moved the first (Task 30)."""
    near = (
        select(Story.id)
        .where(
            Story.centroid.is_not(None),
            Story.last_published_at >= Article.published_at - margin,
            Story.last_published_at <= Article.published_at + margin,
            Story.centroid.cosine_distance(Article.embedding) <= 1 - threshold + _SIM_SLACK,
        )
        .correlate(Article)
        .lateral()
    )
    ids = (
        select(near.c.id)
        .select_from(Article)
        .join(near, true())
        .where(Article.id.in_(chunk))
        .distinct()
    )
    return list(session.execute(select(*_STORY_COLS).where(Story.id.in_(ids))))


def _window_stories(session: Session, rows: dict[int, Any], margin: timedelta) -> list[Any]:
    """The stories of the whole window around the articles of a chunk: what `assign_pending` read
    before Task 29, kept for the case where `_candidate_stories` fails."""
    query = select(*_STORY_COLS).where(Story.centroid.is_not(None))
    dates = [r.published_at for r in rows.values()]
    try:
        query = query.where(
            Story.last_published_at >= min(dates) - margin,
            Story.last_published_at <= max(dates) + margin,
        )
    except OverflowError:
        pass  # an impossible date among the articles: take every story, skip that article later
    return list(session.execute(query))


@dataclass
class _Pending:
    id: int
    published_at: datetime
    embedding: Any


def _cluster_of(row: Any) -> _Cluster:
    return _Cluster(
        id=row.id,
        raw=np.asarray(row.centroid, dtype=np.float32),
        count=row.article_count,
        first=row.first_published_at,
        last=row.last_published_at,
        primary=row.primary_article_id,
    )


def assign_pending(
    session: Session,
    should_stop: Callable[[], bool] | None = None,
    threshold: float = 0.78,
    window_hours: int = 72,
    touched: dict[int, np.ndarray] | None = None,
    embeddings: dict[int, np.ndarray] | None = None,
    notes: list[str] | None = None,
) -> int:
    """Put every embedded article without a story into one, oldest first. `should_stop` is asked
    before each article: when it says yes the rest stay as they are (no story yet) and the next
    cycle takes them, so a long backlog is spread over cycles instead of outliving the job.
    `touched`, when given, receives the id and centroid of every story written (new or changed).
    `embeddings` holds the vectors the embed stage just wrote (id -> vector): they are not read
    again. `notes` receives what a green cycle should still say (a fallback to the old reading).

    Same rule as `assign_story` (nearest story in the +-window_hours around the article, merge at
    similarity >= threshold, else a new story), but the candidates of each chunk are found by the
    database (only the nearest story of each article is read) and compared in memory with the
    stories this run already wrote, and the result is written every CLUSTER_CHUNK articles. The
    per-article version spent one database round trip per article, which dominates against a
    remote database; reading the whole window instead spent most of the monthly transfer."""
    ids = list(
        session.scalars(
            select(Article.id)
            .where(Article.story_id.is_(None), Article.embedding.is_not(None))
            .order_by(Article.published_at, Article.id)
        ).all()
    )
    if not ids:
        return 0
    margin = timedelta(hours=window_hours)
    index = _Index(len(ids) + 1)
    have = embeddings or {}
    done = 0
    fallbacks = 0
    stopped = False
    for base in range(0, len(ids), CLUSTER_CHUNK):
        chunk = ids[base : base + CLUSTER_CHUNK]
        # asked before the chunk is read, not after: the reading is the expensive part. The answer
        # is used for the first article, so should_stop is still asked once per article.
        first_stop = should_stop() if should_stop is not None else False
        if first_stop:
            break
        rows: dict[int, _Pending] = {
            r.id: _Pending(r.id, r.published_at, have.get(r.id))
            for r in session.execute(
                select(Article.id, Article.published_at).where(Article.id.in_(chunk))
            )
        }
        missing = [i for i in chunk if i not in have]
        if missing:
            for r in session.execute(
                select(Article.id, Article.embedding).where(Article.id.in_(missing))
            ):
                rows[r.id].embedding = r.embedding
        try:
            candidates = _candidate_stories(session, chunk, margin, threshold)
        except Exception as exc:  # noqa: BLE001 - an optimisation must not stop the cycle
            session.rollback()
            fallbacks += 1
            log.warning(
                "cluster: candidate query failed (%s), reading the window", type(exc).__name__
            )
            candidates = _window_stories(session, rows, margin)
        known = {cl.id for cl in index.clusters if cl.id is not None}
        for row in sorted(candidates, key=lambda r: r.id):
            if row.id not in known:  # the copy in the index is the current one
                index.add(_cluster_of(row))
        placed: list[tuple[int, int]] = []
        for off, article_id in enumerate(chunk):
            if off and should_stop is not None and should_stop():
                stopped = True
                break
            n = base + off
            if n and n % CLUSTER_PROGRESS_EVERY == 0:
                log.info("cluster: %d of %d articles", n, len(ids))
            try:
                k = _place(index, rows[article_id], threshold, margin)
            except Exception as exc:  # noqa: BLE001 - containment boundary: one article must not stop the cycle
                log.warning("article %s not clustered: %s", article_id, type(exc).__name__)
                continue
            placed.append((article_id, k))
            done += 1
        written = _write_back(session, index, placed)
        if touched is not None:
            touched.update(written)
        if stopped:
            break
    if fallbacks and notes is not None:
        notes.append(
            f"cluster: the candidate query failed in {fallbacks} chunk(s), the whole window was read"
        )
    return done


_STORY_COLS = (
    Story.id,
    Story.centroid,
    Story.article_count,
    Story.first_published_at,
    Story.last_published_at,
    Story.primary_article_id,
)


def _place(index: _Index, art: Any, threshold: float, margin: timedelta) -> int:
    """Decide the story of one article and update it in memory. Everything that can fail runs
    before anything is changed, so a failing article leaves the index as it was."""
    pub: datetime = art.published_at
    vec = np.asarray(art.embedding, dtype=np.float32)
    lo, hi = _micros(pub - margin), _micros(pub + margin)
    norm = float(np.linalg.norm(vec))
    query = vec / norm if norm > 0 else vec
    best = index.nearest(query, lo, hi)
    if best is not None and best[1] >= threshold:
        k = best[0]
        cl = index.clusters[k]
        centroid = (cl.raw * cl.count + vec) / (cl.count + 1)
        cnorm = float(np.linalg.norm(centroid))
        cl.raw = centroid / cnorm if cnorm > 0 else centroid
        cl.count += 1
    else:
        cl = _Cluster(id=None, raw=vec, count=1, first=pub, last=None, primary=None)
        k = len(index.clusters)
        index.clusters.append(cl)
    if cl.first is None or pub <= cl.first:
        cl.first, cl.primary = pub, art.id
    elif cl.primary is None:
        cl.primary = art.id
    if cl.last is None or pub > cl.last:
        cl.last = pub
    cl.dirty = True
    index.refresh(k)
    return k


def group_vectors(
    times: list[datetime],
    vectors: np.ndarray,
    threshold: float = 0.78,
    window: timedelta = timedelta(hours=72),
) -> list[int]:
    """One group number per row, by the same rule as `assign_pending`, oldest first, without a
    database."""
    index = _Index(len(times) + 1)
    found = [0] * len(times)
    for n in sorted(range(len(times)), key=lambda i: (times[i], i)):
        found[n] = _place(index, _Pending(n, times[n], vectors[n]), threshold, window)
    return found


def pairwise_f1(pred: dict[int, int], gold: dict[int, int]) -> float:
    ids = sorted(set(pred) & set(gold))

    def pairs(labels: dict[int, int]) -> set[tuple[int, int]]:
        return {(a, b) for k, a in enumerate(ids) for b in ids[k + 1 :] if labels[a] == labels[b]}

    p, g = pairs(pred), pairs(gold)
    if not p and not g:
        return 1.0
    tp = len(p & g)
    if tp == 0:
        return 0.0
    precision, recall = tp / len(p), tp / len(g)
    return 2 * precision * recall / (precision + recall)
