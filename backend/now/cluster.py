"""Embeddings and incremental clustering of articles into stories."""

import hashlib
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import numpy as np
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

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


def embed_pending(session: Session) -> int:
    rows = session.scalars(select(Article).where(Article.embedding.is_(None))).all()
    if not rows:
        return 0
    vecs = embed([f"{a.title}. {a.extract}" for a in rows])
    for art, vec in zip(rows, vecs, strict=True):
        art.embedding = vec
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


def _write_back(session: Session, index: _Index, placed: list[tuple[int, int]]) -> None:
    """Persist the chunk in a few statements: new stories, changed stories, and the articles'
    story ids; one commit. `placed` is (article id, position of its story in the index)."""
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
    for cl, obj in zip(fresh, objs, strict=True):
        cl.id = obj.id
        cl.dirty = False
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


def assign_pending(
    session: Session,
    should_stop: Callable[[], bool] | None = None,
    threshold: float = 0.78,
    window_hours: int = 72,
) -> int:
    """Put every embedded article without a story into one, oldest first. `should_stop` is asked
    before each article: when it says yes the rest stay as they are (no story yet) and the next
    cycle takes them, so a long backlog is spread over cycles instead of outliving the job.

    Same rule as `assign_story` (nearest story in the +-window_hours around the article, merge at
    similarity >= threshold, else a new story), but the stories of the window are read once and
    compared in memory, and the result is written every CLUSTER_CHUNK articles. The per-article
    version spent one database round trip per article, which dominates against a remote database."""
    ids = list(
        session.scalars(
            select(Article.id)
            .where(Article.story_id.is_(None), Article.embedding.is_not(None))
            .order_by(Article.published_at, Article.id)
        ).all()
    )
    if not ids:
        return 0
    # the same condition as the id query, not an IN list: with more than 65,535 pending articles a
    # bind parameter per id exceeds PostgreSQL's limit and clustering would fail every cycle
    span = session.execute(
        select(func.min(Article.published_at), func.max(Article.published_at)).where(
            Article.story_id.is_(None), Article.embedding.is_not(None)
        )
    ).one()
    margin = timedelta(hours=window_hours)
    query = select(*_STORY_COLS).where(Story.centroid.is_not(None))
    try:
        query = query.where(
            Story.last_published_at >= span[0] - margin, Story.last_published_at <= span[1] + margin
        )
    except OverflowError:
        pass  # an impossible date among the pending articles: take every story, skip that article later
    stories = list(session.execute(query))
    index = _Index(len(stories) + len(ids))
    for row in sorted(stories, key=lambda r: r.id):
        index.add(
            _Cluster(
                id=row.id,
                raw=np.asarray(row.centroid, dtype=np.float32),
                count=row.article_count,
                first=row.first_published_at,
                last=row.last_published_at,
                primary=row.primary_article_id,
            )
        )
    done = 0
    placed: list[tuple[int, int]] = []
    stopped = False
    for base in range(0, len(ids), CLUSTER_CHUNK):
        chunk = ids[base : base + CLUSTER_CHUNK]
        rows = {
            r.id: r
            for r in session.execute(
                select(Article.id, Article.published_at, Article.embedding).where(
                    Article.id.in_(chunk)
                )
            )
        }
        placed = []
        for off, article_id in enumerate(chunk):
            if should_stop is not None and should_stop():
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
        _write_back(session, index, placed)
        if stopped:
            break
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
