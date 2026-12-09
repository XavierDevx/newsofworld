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


def test_unsupported_claim_is_rendered_as_no_source() -> None:
    summary = StorySummary([Claim("ok", [1]), Claim("invented", [99])])
    out = to_public_json(summary, {1, 2})
    assert out["claims"][0] == {"text": "ok", "article_ids": [1], "supported": True, "label": None}
    assert out["claims"][1]["supported"] is False
    assert out["claims"][1]["label"] == "no source"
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
    env = {
        "NOW_LLM_PROVIDER": name,
        "NOW_LLM_MODEL": "some-model",
        "GEMINI_API_KEY": "g",
        "DEEPSEEK_API_KEY": "d",
    }
    provider = provider_from_env(env, client)
    assert isinstance(provider, GeminiProvider if name == "gemini" else DeepSeekProvider)
    assert len(summarize_story(provider, ARTS).claims) == 2


def test_gemini_needs_an_explicit_model() -> None:
    with pytest.raises(ValueError, match="NOW_LLM_MODEL"):
        provider_from_env({"NOW_LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "g"})


def test_empty_summary_is_not_cached_so_the_next_cycle_retries(session: Session) -> None:
    sid = make_story(session)
    empty = FakeProvider(json.dumps({"claims": []}))
    trusted = {"src-a", "src-b", "src-c"}
    assert enrich_story(session, empty, sid, trusted) is False
    assert session.get(StorySummaryRow, sid) is None
    good = FakeProvider(GOOD)
    assert enrich_story(session, good, sid, trusted) is True  # not blocked by the empty answer
    assert good.calls == 1


class _Tagged(FakeProvider):
    def __init__(self, reply: str, model_id: str) -> None:
        super().__init__(reply)
        self.model_id = model_id


def test_changing_the_model_or_the_prompt_rebuilds_the_cached_summary(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import now.enrich as enrich_module

    sid = make_story(session)
    trusted = {"src-a", "src-b", "src-c"}
    first = _Tagged(GOOD, "gemini:model-1")
    enrich_story(session, first, sid, trusted)
    assert enrich_story(session, first, sid, trusted) is False  # same model, same prompt: cached
    second = _Tagged(GOOD, "gemini:model-2")
    assert enrich_story(session, second, sid, trusted) is True and second.calls == 1
    monkeypatch.setattr(enrich_module, "PROMPT_VERSION", "other-instructions")
    assert enrich_story(session, second, sid, trusted) is True and second.calls == 2


def test_an_empty_key_counts_as_missing() -> None:
    """An unset GitHub secret reaches the worker as an empty string, not as an absent variable."""
    import pytest

    from now.llm import provider_from_env

    with pytest.raises(KeyError, match="GEMINI_API_KEY"):
        provider_from_env(
            {"NOW_LLM_PROVIDER": "gemini", "NOW_LLM_MODEL": "m", "GEMINI_API_KEY": ""}
        )
    with pytest.raises(KeyError, match="DEEPSEEK_API_KEY"):
        provider_from_env({"NOW_LLM_PROVIDER": "deepseek", "DEEPSEEK_API_KEY": ""})
    assert provider_from_env({"NOW_LLM_PROVIDER": "", "NOW_LLM_MODEL": "m", "GEMINI_API_KEY": "k"})
