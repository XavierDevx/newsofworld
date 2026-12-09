"""Story enrichment: cached, cited summaries produced only in the worker."""

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from now.llm import MAX_ARTICLES, LLMProvider, StorySummary, summarize_story, verify_citations
from now.models import Article
from now.models import StorySummary as StorySummaryRow
from now.trend import ArticleRow

SIN_FUENTE = "sin fuente"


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
                "label": None if ok else SIN_FUENTE,
            }
        )
    return {"claims": claims}


def content_hash(articles: list[ArticleRow]) -> str:
    payload = json.dumps([(a.id, a.title, a.extract) for a in articles], sort_keys=True)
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
    query = select(Article).where(
        Article.story_id == story_id, Article.source_id.in_(trusted_sources)
    )
    rows = session.scalars(
        query.order_by(Article.published_at, Article.id).limit(MAX_ARTICLES)
    ).all()
    if not rows:
        return False
    articles = [
        ArticleRow(
            a.id, a.source_id, a.title, a.extract, a.published_at, a.agency, a.syndication_key
        )
        for a in rows
    ]
    digest = content_hash(articles)
    existing = session.get(StorySummaryRow, story_id)
    if existing is not None and existing.content_hash == digest:
        return False
    summary = summarize_story(provider, articles)
    payload = to_public_json(summary, {a.id for a in articles})
    if existing is None:
        session.add(StorySummaryRow(story_id=story_id, content_hash=digest, summary_json=payload))
    else:
        existing.content_hash, existing.summary_json = digest, payload
    session.commit()
    return True
