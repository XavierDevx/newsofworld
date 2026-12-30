import json
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from now.enrich import enrich_story, to_public_json
from now.ingest import ensure_source
from now.llm import (
    Claim,
    DeepSeekProvider,
    GeminiProvider,
    LLMCut,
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


def test_a_rebuilt_summary_is_stamped_again_so_it_is_not_picked_for_work_again(
    session: Session,
) -> None:
    """Task 32: the candidate query compares the summary's date with the story's last article."""
    from datetime import UTC, datetime, timedelta

    from now.models import StorySummary as Row

    sid = make_story(session)
    trusted = {"src-a", "src-b", "src-c"}
    enrich_story(session, _Tagged(GOOD, "gemini:model-1"), sid, trusted)
    row = session.get(Row, sid)
    assert row is not None
    row.created_at = datetime.now(UTC) - timedelta(days=1)
    session.commit()
    assert enrich_story(session, _Tagged(GOOD, "gemini:model-2"), sid, trusted) is True
    session.expire_all()
    row = session.get(Row, sid)
    assert row is not None and row.created_at > datetime.now(UTC) - timedelta(minutes=5)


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


BOTH = json.dumps(
    {
        "claims": [
            {
                "text": "A quake struck the coast.",
                "text_es": "Un sismo sacudió la costa.",
                "article_ids": [1],
            },
            {
                "text": "A tsunami warning was issued.",
                "text_es": "Se emitió una alerta de tsunami.",
                "article_ids": [2],
            },
            {"text": "Invented detail.", "text_es": "Detalle inventado.", "article_ids": [99]},
        ]
    }
)


def test_the_prompt_asks_for_both_languages_in_one_call() -> None:
    from now.llm import build_prompt

    prompt = build_prompt(ARTS)
    assert '"text_es"' in prompt and "Spanish" in prompt and "English" in prompt
    provider = FakeProvider(BOTH)
    summarize_story(provider, ARTS)
    assert provider.calls == 1


def test_both_languages_share_the_citations_and_the_verdict() -> None:
    """The Spanish claim is the same claim: same ids, same supported/label, same order."""
    out = to_public_json(summarize_story(FakeProvider(BOTH), ARTS), {1, 2})
    english, spanish = out["claims"], out["translations"]["es"]["claims"]
    assert [c["text"] for c in spanish] == [
        "Un sismo sacudió la costa.",
        "Se emitió una alerta de tsunami.",
        "Detalle inventado.",
    ]
    for en, es in zip(english, spanish, strict=True):
        assert {k: v for k, v in en.items() if k != "text"} == {
            k: v for k, v in es.items() if k != "text"
        }
    assert [c["supported"] for c in spanish] == [True, True, False]
    assert spanish[2]["label"] == "no source" and spanish[2]["article_ids"] == []


@pytest.mark.parametrize(
    "bad_es",
    [None, "", "   ", 7, ["x"], "<script></script>", "[](http://x.example)"],
)
def test_a_claim_without_a_usable_spanish_text_drops_the_whole_spanish_version(
    bad_es: object,
) -> None:
    """All or nothing: the two lists must stay aligned, so one bad claim removes the Spanish
    version, and the English summary is still stored."""
    claims = [
        {"text": "One.", "text_es": "Uno.", "article_ids": [1]},
        {"text": "Two.", "text_es": bad_es, "article_ids": [2]},
    ]
    summary = summarize_story(FakeProvider(json.dumps({"claims": claims})), ARTS)
    out = to_public_json(summary, {1, 2})
    assert [c["text"] for c in out["claims"]] == ["One.", "Two."]
    assert "translations" not in out


def test_a_missing_text_es_key_is_not_an_error_and_the_old_shape_still_works() -> None:
    out = to_public_json(summarize_story(FakeProvider(GOOD), ARTS), {1, 2})
    assert len(out["claims"]) == 2 and "translations" not in out


def test_the_spanish_text_is_cleaned_like_the_english_one() -> None:
    reply = json.dumps(
        {
            "claims": [
                {
                    "text": "One.",
                    "text_es": "Uno <b>negrita</b> [aquí](https://x.example) www.malo.example fin.",
                    "article_ids": [1],
                }
            ]
        }
    )
    out = to_public_json(summarize_story(FakeProvider(reply), ARTS), {1, 2})
    assert out["translations"]["es"]["claims"][0]["text"] == "Uno negrita aquí fin."


def test_enrich_stores_both_languages_and_a_prompt_change_rebuilds_them(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import now.enrich as enrich_module

    sid = make_story(session)
    trusted = {"src-a", "src-b", "src-c"}
    # an old summary, written before Task 16: English only, under another prompt version
    monkeypatch.setattr(enrich_module, "PROMPT_VERSION", "before-task-16")
    assert enrich_story(session, FakeProvider(GOOD), sid, trusted_sources=trusted)
    row = session.get(StorySummaryRow, sid)
    assert row is not None and "translations" not in row.summary_json
    monkeypatch.undo()
    provider = FakeProvider(BOTH)
    assert enrich_story(session, provider, sid, trusted_sources=trusted)  # rebuilt, one call
    assert provider.calls == 1
    session.refresh(row)
    assert row.summary_json["translations"]["es"]["claims"][0]["text"].startswith("Un sismo")
    assert not enrich_story(session, provider, sid, trusted_sources=trusted)  # cached now
    assert provider.calls == 1


# ------------------------------------------------ Task 23: pauses on 429 and 503


def _sequence(*answers: httpx.Response) -> tuple[httpx.Client, list[httpx.Request]]:
    seen: list[httpx.Request] = []
    queue = list(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return queue.pop(0) if len(queue) > 1 else queue[0]

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


GEMINI_OK = httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "hi"}]}}]})
DEEPSEEK_OK = httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})


def test_a_429_is_asked_again_after_a_pause_and_the_answer_is_used() -> None:
    client, seen = _sequence(httpx.Response(429), httpx.Response(503), GEMINI_OK)
    paused: list[float] = []
    provider = GeminiProvider("k", "m", client=client, sleep=paused.append)
    assert provider.generate("p") == "hi"
    assert paused == [5.0, 15.0] and len(seen) == 3


def test_deepseek_is_asked_again_too() -> None:
    client, _ = _sequence(httpx.Response(429), DEEPSEEK_OK)
    paused: list[float] = []
    assert DeepSeekProvider("k", client=client, sleep=paused.append).generate("p") == "hi"
    assert paused == [5.0]


def test_the_servers_retry_after_is_used_when_it_is_sensible() -> None:
    client, _ = _sequence(httpx.Response(429, headers={"Retry-After": "7"}), GEMINI_OK)
    paused: list[float] = []
    GeminiProvider("k", "m", client=client, sleep=paused.append).generate("p")
    assert paused == [7.0]


def test_a_retry_after_that_is_too_long_is_not_waited_for() -> None:
    client, seen = _sequence(httpx.Response(429, headers={"Retry-After": "120"}), GEMINI_OK)
    paused: list[float] = []
    with pytest.raises(httpx.HTTPStatusError):
        GeminiProvider("k", "m", client=client, sleep=paused.append).generate("p")
    assert paused == [] and len(seen) == 1


def test_after_three_pauses_the_failure_is_reported() -> None:
    client, seen = _sequence(httpx.Response(429))
    paused: list[float] = []
    with pytest.raises(httpx.HTTPStatusError):
        GeminiProvider("k", "m", client=client, sleep=paused.append).generate("p")
    assert paused == [5.0, 15.0, 45.0] and len(seen) == 4


def test_other_errors_are_not_retried() -> None:
    client, seen = _sequence(httpx.Response(400))
    paused: list[float] = []
    with pytest.raises(httpx.HTTPStatusError):
        GeminiProvider("k", "m", client=client, sleep=paused.append).generate("p")
    assert paused == [] and len(seen) == 1


def test_a_provider_stops_pausing_when_its_budget_is_spent() -> None:
    """With the day's quota gone every call gets 429: after RETRY_BUDGET_S of pauses it fails fast."""
    client, seen = _sequence(httpx.Response(429))
    paused: list[float] = []
    provider = GeminiProvider("k", "m", client=client, sleep=paused.append)
    failures = 0
    for _ in range(10):
        try:
            provider.generate("p")
        except httpx.HTTPStatusError:
            failures += 1
    assert failures == 10
    assert sum(paused) <= 300.0
    before = len(seen)
    with pytest.raises(httpx.HTTPStatusError):
        provider.generate("p")
    assert len(seen) == before + 1  # no pause left: one try, no retries


# ------------------------------------------------ Task 27: findings of the independent review (SNT-10)


@pytest.mark.parametrize(
    "value", ["Wed, 21 Oct 2015 07:28:00 GMT", "0", "nan", "inf", "-3", "soon"]
)
def test_an_unusable_retry_after_falls_back_to_the_usual_pauses(value: str) -> None:
    client, _ = _sequence(httpx.Response(429, headers={"Retry-After": value}), GEMINI_OK)
    paused: list[float] = []
    GeminiProvider("k", "m", client=client, sleep=paused.append).generate("p")
    assert paused == [5.0]


def test_the_key_never_reaches_an_error_message_or_a_log(caplog: pytest.LogCaptureFixture) -> None:
    """The key travels in a header: after retries and a final failure it must be in neither the
    exception text nor any log record (the worker reports the exception type only, but a provider
    used elsewhere should not leak it either)."""
    secret = "not-a-real-key-canary"
    for make in (
        lambda c: GeminiProvider(secret, "m", client=c, sleep=lambda s: None),
        lambda c: DeepSeekProvider(secret, client=c, sleep=lambda s: None),
    ):
        client, _ = _sequence(httpx.Response(429))
        provider = make(client)
        with caplog.at_level("DEBUG"), pytest.raises(httpx.HTTPStatusError) as err:
            provider.generate("p")
        assert secret not in str(err.value) and secret not in repr(err.value)
        assert secret not in repr(provider)
        assert all(secret not in r.getMessage() for r in caplog.records)


def test_enrich_story_does_not_download_the_embeddings(session: Session, engine: Engine) -> None:
    """Task 29: it only uses title, extract and date; an embedding is about 4 KB per article."""
    from sqlalchemy import event

    sid = make_story(session)
    seen: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        if "FROM articles" in statement and statement.lstrip().upper().startswith("SELECT"):
            seen.append(statement.split(" FROM ")[0])

    event.listen(engine, "before_cursor_execute", record)
    try:
        enrich_story(session, FakeProvider(GOOD), sid, trusted_sources={"src-a", "src-b", "src-c"})
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert seen and all("articles.embedding" not in s for s in seen)


@pytest.mark.parametrize(
    ("name", "body"),
    [
        ("deepseek", {"choices": [{"message": {"content": "{"}, "finish_reason": "length"}]}),
        (
            "gemini",
            {"candidates": [{"content": {"parts": [{"text": "{"}]}, "finishReason": "MAX_TOKENS"}]},
        ),
    ],
)
def test_an_output_limit_is_sent_and_a_cut_answer_is_its_own_error(
    name: str, body: dict[str, object]
) -> None:
    sent: list[bytes] = []

    def handle(request: httpx.Request) -> httpx.Response:
        sent.append(request.content)
        return httpx.Response(200, json=body)

    env = {"NOW_LLM_PROVIDER": name, "NOW_LLM_MODEL": "m", f"{name.upper()}_API_KEY": "k"}
    client = httpx.Client(transport=httpx.MockTransport(handle))
    with pytest.raises(LLMCut):
        provider_from_env(env, client=client, max_tokens=8192).generate("p")
    assert b"8192" in sent[0]
