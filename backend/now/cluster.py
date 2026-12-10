"""Embeddings and incremental clustering of articles into stories."""

import hashlib
import logging
import os
from collections.abc import Callable
from datetime import timedelta
from typing import Any, Protocol

import numpy as np
from sqlalchemy import select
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


def assign_pending(
    session: Session, should_stop: Callable[[], bool] | None = None, **kw: Any
) -> int:
    """Put every embedded article without a story into one, oldest first. `should_stop` is asked
    before each article: when it says yes the rest stay as they are (no story yet) and the next
    cycle takes them, so a long backlog is spread over cycles instead of outliving the job."""
    ids = session.scalars(
        select(Article.id)
        .where(Article.story_id.is_(None), Article.embedding.is_not(None))
        .order_by(Article.published_at)
    ).all()
    done = 0
    for n, i in enumerate(ids):
        if should_stop is not None and should_stop():
            break
        if n and n % CLUSTER_PROGRESS_EVERY == 0:
            log.info("cluster: %d of %d articles", n, len(ids))
        try:
            assign_story(session, i, **kw)
        except Exception as exc:  # noqa: BLE001 - containment boundary: one article must not stop the cycle
            session.rollback()
            log.warning("article %s not clustered: %s", i, type(exc).__name__)
            continue
        done += 1
    return done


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
