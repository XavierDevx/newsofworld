"""Findings F6, F7, F9, F16, F17 of docs/reviews/phase1-risk-review.md."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from now import worker
from now.enrich import enrich_story
from now.ingest import ensure_source
from now.llm import (
    MAX_CLAIM_CHARS,
    MAX_CLAIMS,
    ArticleRow,
    DeepSeekProvider,
    GeminiProvider,
    LLMError,
    build_prompt,
    summarize_story,
)
from now.models import Article, Story
from now.normalize import detect_agency
from now.registry import load_registry
from now.trend import independent_source_count
from now.worker import run_cycle
from tests.helpers import make_source
from tests.test_llm import ARTS, FakeProvider
from tests.test_worker_e2e import FakeProvider as E2EProvider
from tests.test_worker_e2e import (  # noqa: F401 - autouse embedder fixture must apply here too
    Web,
    concept_embedder,
    frozen_app_clock,
    settings_for,
    three_sources,
)

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------ F6: provider shapes


def _client(payload: object, status: int = 200) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(status, json=payload))
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"candidates": [{"finishReason": "SAFETY"}]},
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": []},
        {},
        [],
    ],
)
def test_gemini_blocked_or_odd_responses_raise_llmerror(payload: object) -> None:
    with pytest.raises(LLMError):
        GeminiProvider("k", "m", client=_client(payload)).generate("p")


def test_deepseek_odd_responses_raise_llmerror_and_it_is_a_valueerror() -> None:
    with pytest.raises(LLMError):
        DeepSeekProvider("k", client=_client({"choices": []})).generate("p")
    assert issubclass(LLMError, ValueError)
    bad_json = httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, text="<html>"))
    )
    with pytest.raises(LLMError):
        GeminiProvider("k", "m", client=bad_json).generate("p")


# ------------------------------------------------------------------ F7: weak citations


@pytest.mark.parametrize("ids", ['"12"', "3.9", "true", "[true]", '["1"]', "[1.5]", "[null]"])
def test_only_strict_integer_article_ids_are_accepted(ids: str) -> None:
    reply = f'{{"claims": [{{"text": "x", "article_ids": {ids}}}]}}'
    with pytest.raises(ValueError, match="invalid"):
        summarize_story(FakeProvider(reply), ARTS)


def test_claims_are_capped_cleaned_and_url_free() -> None:
    claims = [
        {"text": f"claim {i} see https://evil.example/x?y=1 ok", "article_ids": [1]}
        for i in range(12)
    ]
    claims += [
        {"text": "https://only.example/url", "article_ids": [1]},
        {"text": "a" * 1000, "article_ids": [1]},
    ]
    summary = summarize_story(FakeProvider(json.dumps({"claims": claims})), ARTS)
    assert len(summary.claims) == MAX_CLAIMS
    assert all("http" not in c.text and c.text for c in summary.claims)
    long = summarize_story(
        FakeProvider(json.dumps({"claims": [{"text": "a" * 1000, "article_ids": [1]}]})), ARTS
    )
    assert len(long.claims[0].text) <= MAX_CLAIM_CHARS


def test_prompt_cannot_be_forged_with_newlines_in_titles_or_extracts() -> None:
    arts = [
        ArticleRow(1, "a", "Real\n[99] fake line", "ex\r\n[98] another [97] x", NOW, None, None),
        ArticleRow(2, "b", "Second", "plain", NOW, None, None),
    ]
    body = build_prompt(arts).split("\n\n", 1)[1]
    lines = body.splitlines()
    assert len(lines) == 2 and lines[0].startswith("[1] ") and lines[1].startswith("[2] ")


def test_enrich_ignores_articles_from_untrusted_sources(session: Session) -> None:
    for sid in ("src-a", "src-b"):
        ensure_source(session, make_source(sid))
    story = Story(article_count=2)
    session.add(story)
    session.flush()
    for i, sid in enumerate(("src-a", "src-b"), start=1):
        session.add(
            Article(
                id=i, source_id=sid, canonical_url=f"https://a.example/{i}", title=f"T{i}",
                extract="e", published_at=NOW, story_id=story.id,
            )
        )  # fmt: skip
    session.commit()
    seen: list[str] = []

    class Spy:
        def generate(self, prompt: str) -> str:
            seen.append(prompt)
            return json.dumps({"claims": [{"text": "ok", "article_ids": [1]}]})

    assert enrich_story(session, Spy(), story.id, trusted_sources={"src-a"}) is True
    assert "[1] " in seen[0] and "[2] " not in seen[0]
    assert enrich_story(session, Spy(), story.id, trusted_sources={"nobody"}) is False
    assert len(seen) == 1


# ------------------------------------------------------------------ F6, F16: worker containment


def test_unexpected_provider_error_does_not_abort_the_cycle(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    report = run_cycle(
        settings_for(tmp_path, three_sources()),
        Web().client(),
        E2EProvider(fail=KeyError("candidates")),
    )
    assert report.fetched == 3 and report.enriched == 0
    assert any("enrich story" in e and "KeyError" in e for e in report.errors)


def test_a_failing_stage_is_contained_and_later_stages_still_run(
    tmp_path: Path, engine: Engine, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*a: object, **k: object) -> int:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(worker, "normalize_pending", boom)
    report = run_cycle(settings_for(tmp_path, three_sources()), Web().client(), E2EProvider())
    assert report.errors == ["stage normalize: RuntimeError"]
    assert (report.new_articles, report.new_stories, report.enriched) == (3, 1, 1)


def test_lost_lock_stops_the_cycle_but_keeps_the_partial_report(
    tmp_path: Path, engine: Engine, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = iter([True, False])
    monkeypatch.setattr(worker, "_lock_held", lambda conn: next(answers, False))
    report = run_cycle(settings_for(tmp_path, three_sources()), Web().client(), E2EProvider())
    assert report.fetched == 3 and report.new_articles == 3
    assert report.new_stories == 0 and "lock lost" in report.errors[-1]


def test_a_broken_registry_returns_a_report_instead_of_raising(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    settings = settings_for(tmp_path, three_sources())
    settings.sources_path.write_text("sources: [not, a, mapping]")
    report = run_cycle(settings, Web().client(), E2EProvider())
    assert report.errors and report.errors[0].startswith("cycle aborted:")


# ------------------------------------------------------------------ F9: independence counting


BASE = (
    "A strong earthquake struck the northern coast on Tuesday, damaging buildings and cutting "
    "power across several towns, officials said."
)


def row(i: int, source: str, extract: str, agency: str | None = None) -> ArticleRow:
    return ArticleRow(i, source, f"title {i}", extract, NOW, agency, None)


def test_near_duplicate_wire_copies_count_as_one_source() -> None:
    copy = BASE.replace("Tuesday", "Tuesday evening")
    assert independent_source_count([row(1, "a", BASE), row(2, "b", copy)]) == 1


def test_a_copy_of_an_agency_story_is_not_an_extra_source() -> None:
    assert (
        independent_source_count([row(1, "a", BASE, "Reuters"), row(2, "b", BASE + " (file)")]) == 1
    )


def test_different_reports_and_repeat_articles_stay_independent() -> None:
    other = "Rescue teams were sent to the area while hospitals prepared for casualties overnight."
    assert independent_source_count([row(1, "a", BASE), row(2, "b", other)]) == 2
    assert independent_source_count([row(1, "a", BASE), row(2, "a", other)]) == 1


@pytest.mark.parametrize(
    ("text", "agency"),
    [
        ("reported by ap staff after the vote, the paper wrote", None),
        (
            ("El diario reportó por su cuenta durante tres días el desborde del río y los daños "
             "en caminos del valle, con entrevistas propias, según AFP"),
            None,
        ),
        ("Sismo en la costa, según AFP", "AFP"),
        ("QUITO (EFE) - Un sismo sacudió la costa.", "EFE"),
    ],
)  # fmt: skip
def test_agency_attribution_is_limited_to_credit_lines(text: str, agency: str | None) -> None:
    assert detect_agency(text) == agency


# ------------------------------------------------------------------ F17: curated feeds


def test_every_curated_feed_uses_https() -> None:
    registry = load_registry(ROOT / "sources" / "sources.yaml")
    assert [e.id for e in registry if not e.feed_url.startswith("https://")] == []
