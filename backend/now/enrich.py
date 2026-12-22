"""Story enrichment: cached, cited summaries produced only in the worker."""

import hashlib
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer

from now.llm import (
    MAX_ARTICLES,
    PROMPT_VERSION,
    LLMProvider,
    StorySummary,
    summarize_story,
    verify_citations,
)
from now.models import Article
from now.models import StorySummary as StorySummaryRow
from now.trend import ArticleRow

NO_SOURCE = "no source"
# of the MAX_ARTICLES a summary reads: how the story began; the rest are its latest reports
FIRST_ARTICLES = 4


def to_public_json(summary: StorySummary, valid_ids: set[int]) -> dict[str, Any]:
    bad = {id(c) for c in verify_citations(summary, valid_ids)}
    claims = []
    for c in summary.claims:
        ok = id(c) not in bad
        claims.append(
            {
                "text": c.text,
                "article_ids": c.article_ids if ok else [],
                "supported": ok,
                "label": None if ok else NO_SOURCE,
            }
        )
    public: dict[str, Any] = {"claims": claims}
    # The Spanish version only when every claim has one: both lists stay aligned one to one (same
    # order, same citations, same verdict), so a reader never gets a half-translated summary.
    if claims and all(c.text_es for c in summary.claims):
        public["translations"] = {
            "es": {
                "claims": [{**claim, "text": c.text_es} for claim, c in zip(claims, summary.claims)]
            }
        }
    return public


def content_hash(articles: list[ArticleRow], tag: str = "") -> str:
    """Cache key: the articles shown to the model, plus the prompt version and model, so a
    change of any of them rebuilds the summary instead of serving a stale one."""
    payload = json.dumps([tag, [(a.id, a.title, a.extract) for a in articles]], sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def enrich_story(
    session: Session,
    provider: LLMProvider,
    story_id: int,
    trusted_sources: set[str],
) -> bool:
    """True when a summary was written; False when the story is empty or the cache is current.
    Only articles from `trusted_sources` (the curated registry) reach the prompt: the argument
    is required so that no caller can forget it and let imported sources inject text."""
    # the embedding (384 floats, about 4 KB) is never used here: do not download it (Task 29)
    query = (
        select(Article)
        .options(defer(Article.embedding))
        .where(Article.story_id == story_id, Article.source_id.in_(trusted_sources))
    )
    # how it began and where it stands: with only the earliest reports, a long story could never
    # change its summary (Task 36)
    first = session.scalars(
        query.order_by(Article.published_at, Article.id).limit(FIRST_ARTICLES)
    ).all()
    latest = session.scalars(
        query.where(Article.id.not_in([a.id for a in first]))
        .order_by(Article.published_at.desc(), Article.id.desc())
        .limit(MAX_ARTICLES - FIRST_ARTICLES)
    ).all()
    rows = [*first, *reversed(latest)]
    if not rows:
        return False
    articles = [
        ArticleRow(
            a.id, a.source_id, a.title, a.extract, a.published_at, a.agency, a.syndication_key
        )
        for a in rows
    ]
    digest = content_hash(articles, f"{PROMPT_VERSION}|{getattr(provider, 'model_id', '')}")
    existing = session.get(StorySummaryRow, story_id)
    if existing is not None and existing.content_hash == digest:
        # checked and current: without the new stamp the story would be a candidate for ever and
        # keep a slot of every cycle (Task 36)
        existing.created_at = func.now()
        session.commit()
        return False
    summary = summarize_story(provider, articles)
    payload = to_public_json(summary, {a.id for a in articles})
    if not payload["claims"]:
        # an empty answer is not cached (the next cycle retries), and a summary built from other
        # articles, another model or another prompt is not served as if it were current
        if existing is not None:
            session.delete(existing)
            session.commit()
        return False
    if existing is None:
        session.add(StorySummaryRow(story_id=story_id, content_hash=digest, summary_json=payload))
    else:
        existing.content_hash, existing.summary_json = digest, payload
        existing.created_at = func.now()  # the candidate query compares it with the last article
    session.commit()
    return True
