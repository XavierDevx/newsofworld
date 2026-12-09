import json
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy.orm import Session

from now.enrich import enrich_story, to_public_json
from now.ingest import ensure_source
from now.llm import (
    Claim,
    DeepSeekProvider,
    GeminiProvider,
    StorySummary,
    provider_from_env,
    summarize_story,
    verify_citations,
)
from now.models import Article, Story
from now.models import StorySummary as StorySummaryRow
from now.trend import ArticleRow
from tests.helpers import make_source

ARTS = [
    ArticleRow(
        1,
        "a",
        "Quake hits coast",
        "A strong quake struck.",
        datetime(2026, 12, 8, tzinfo=UTC),
        None,
        None,
    ),
    ArticleRow(
        2,
        "b",
        "Tsunami warning",
        "Authorities warned of a tsunami.",
        datetime(2026, 12, 8, tzinfo=UTC),
        None,
        None,
    ),
]
GOOD = json.dumps(
    {
        "claims": [
            {"text": "A quake struck the coast.", "article_ids": [1]},
            {"text": "A tsunami warning was issued.", "article_ids": [2]},
        ]
    }
)


class FakeProvider:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls = 0

    def generate(self, prompt: str) -> str:
        self.calls += 1
        return self.reply


def test_verify_citations_flags_nonexistent_article_id() -> None:
    summary = StorySummary(
        [Claim("ok", [1]), Claim("invented", [99]), Claim("no cite", []), Claim("mixed", [1, 99])]
    )
    bad = verify_citations(summary, {1, 2})
    assert [c.text for c in bad] == ["invented", "no cite", "mixed"]


def test_unsupported_claim_is_rendered_as_sin_fuente() -> None:
    summary = StorySummary([Claim("ok", [1]), Claim("invented", [99])])
    out = to_public_json(summary, {1, 2})
    assert out["claims"][0] == {"text": "ok", "article_ids": [1], "supported": True, "label": None}
    assert out["claims"][1]["supported"] is False
    assert out["claims"][1]["label"] == "sin fuente"
    assert out["claims"][1]["article_ids"] == []


def test_summarize_story_parses_fenced_json_and_rejects_garbage() -> None:
    fenced = "```json\n" + GOOD + "\n```"
    assert len(summarize_story(FakeProvider(fenced), ARTS).claims) == 2
    with pytest.raises(ValueError, match="invalid"):
        summarize_story(FakeProvider("not json"), ARTS)


def make_story(session: Session) -> int:
    src = make_source()
    ensure_source(session, src)
    story = Story(article_count=2)
    session.add(story)
    session.flush()
    for a in ARTS:
        session.add(
            Article(
                id=a.id,
                source_id=src.id,
                canonical_url=f"https://a.example/{a.id}",
                title=a.title,
                extract=a.extract,
                published_at=a.published_at,
                story_id=story.id,
            )
        )
    session.commit()
    return story.id


def test_enrich_story_uses_cache_when_hash_unchanged(session: Session) -> None:
    sid = make_story(session)
    provider = FakeProvider(GOOD)
    enrich_story(session, provider, sid, trusted_sources={"src-a", "src-b", "src-c"})
    enrich_story(session, provider, sid, trusted_sources={"src-a", "src-b", "src-c"})
    assert provider.calls == 1
    row = session.get(StorySummaryRow, sid)
    assert row is not None and row.summary_json["claims"][0]["supported"] is True


@pytest.mark.parametrize("name", ["gemini", "deepseek"])
def test_provider_is_swappable_via_config(name: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "generativelanguage" in request.url.host:
            assert "key=" not in str(request.url)  # key travels in a header, never in the URL
            return httpx.Response(
                200, json={"candidates": [{"content": {"parts": [{"text": GOOD}]}}]}
            )
        return httpx.Response(200, json={"choices": [{"message": {"content": GOOD}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    env = {"NOW_LLM_PROVIDER": name, "GEMINI_API_KEY": "g", "DEEPSEEK_API_KEY": "d"}
    provider = provider_from_env(env, client)
    assert isinstance(provider, GeminiProvider if name == "gemini" else DeepSeekProvider)
    assert len(summarize_story(provider, ARTS).claims) == 2
