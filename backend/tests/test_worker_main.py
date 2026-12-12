"""`python -m now.worker` as GitHub Actions runs it: what a missing or broken database prints."""

import pytest

from now import worker


def _env(monkeypatch: pytest.MonkeyPatch, **values: str | None) -> None:
    for name in ("DATABASE_URL", "NOW_LLM_PROVIDER", "NOW_LLM_MODEL", "GEMINI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    base = {"NOW_LLM_PROVIDER": "gemini", "NOW_LLM_MODEL": "m", "GEMINI_API_KEY": "k"}
    for name, value in {**base, **values}.items():
        if value is not None:
            monkeypatch.setenv(name, value)


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_or_empty_database_url_exits_2_and_says_which(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], value: str | None
) -> None:
    """An unset GitHub secret arrives as an empty string; the worker must not fall back to localhost."""
    _env(monkeypatch, DATABASE_URL=value)
    assert worker.main() == 2
    assert "missing environment variable DATABASE_URL" in capsys.readouterr().err


def test_a_database_failure_prints_the_error_class_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The log of a public repository must not get the host, port or user of the database."""
    _env(monkeypatch, DATABASE_URL="postgresql://secretuser:pw@db.internal.example:5432/prod")
    monkeypatch.setattr(worker, "run_cycle", _boom)
    assert worker.main() == 1
    out = capsys.readouterr()
    text = out.out + out.err
    assert "cycle aborted: OperationalError" in text
    for private in ("secretuser", "db.internal.example", "5432", "pw@"):
        assert private not in text


def _boom(*_args: object, **_kwargs: object) -> None:
    from sqlalchemy.exc import OperationalError

    raise OperationalError(
        "SELECT 1", {}, Exception('connection to server at "db.internal.example"')
    )


def _report(attempted: int, errors: list[str]) -> worker.CycleReport:
    return worker.CycleReport(enrich_attempted=attempted, errors=errors)


def test_routine_problems_keep_the_run_green() -> None:
    """A feed that fails and a minority of failed summaries (a 429, an output that did not
    validate) are listed in the report but are not a failed run."""
    errors = ["feed un-news: HTTP 404"] + [f"enrich story {i}: HTTPStatusError" for i in (1, 2, 3)]
    assert worker.exit_code(_report(30, errors)) == 0
    assert worker.exit_code(_report(0, [])) == 0


@pytest.mark.parametrize(
    ("attempted", "failed", "expected"),
    [(30, 15, 0), (30, 16, 1), (30, 30, 1), (1, 1, 1), (2, 1, 0)],
)
def test_run_fails_only_when_most_summaries_fail(
    attempted: int, failed: int, expected: int
) -> None:
    """Exactly half is still routine; more than half (a dead key, a wrong model name) is not."""
    errors = [f"enrich story {i}: HTTPStatusError" for i in range(failed)]
    assert worker.exit_code(_report(attempted, errors)) == expected


@pytest.mark.parametrize(
    "error",
    [
        "all feeds failed",
        "stage enrich: OperationalError",
        "stage cluster: ValueError",
        "cycle aborted: OperationalError",
        "lock lost: cycle stopped",
        "another cycle is running",
    ],
)
def test_any_stage_or_cycle_failure_still_fails_the_run(error: str) -> None:
    """Even with every summary fine, a failed stage or cycle is never routine."""
    assert worker.exit_code(_report(30, [error])) == 1


def test_the_enrich_slots_go_to_the_stories_that_need_a_summary(session: object) -> None:
    """Stories of two or more articles without a summary, or with one older than their last
    article, the biggest first; not the ones already summarised, not single articles, not stories
    made only of sources outside the registry (Task 32)."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy.orm import Session

    from now.models import Article, Source, Story
    from now.models import StorySummary as Row

    assert isinstance(session, Session)
    now = datetime.now(UTC)
    for sid in ("trusted", "imported"):
        session.add(
            Source(
                id=sid, name=sid, feed_url=f"https://{sid}.example/rss", access_policy="link_only"
            )
        )
    session.flush()

    def story(count: int, hours: float, source: str = "trusted") -> Story:
        st = Story(article_count=count, last_published_at=now - timedelta(hours=hours))
        session.add(st)
        session.flush()
        session.add(
            Article(
                source_id=source,
                canonical_url=f"https://x.example/{st.id}",
                title="t",
                published_at=now - timedelta(hours=hours),
                story_id=st.id,
            )
        )
        return st

    big_old = story(5, 60)
    mid = story(2, 10)
    small = story(2, 3)
    single = story(1, 1)
    outside = story(9, 200)
    done = story(8, 5)
    stale = story(4, 2)
    imported = story(7, 4, "imported")
    session.flush()
    session.add(Row(story_id=done.id, content_hash="h", summary_json={"claims": []}))
    session.add(
        Row(
            story_id=stale.id,
            content_hash="h",
            summary_json={"claims": []},
            created_at=now - timedelta(hours=5),  # older than its last article (2 h ago)
        )
    )
    session.commit()
    cutoff = now - timedelta(hours=72)
    got = worker.enrich_candidates(session, cutoff, 10, {"trusted"})
    assert got == [big_old.id, stale.id, small.id, mid.id]  # equal size: the newest first
    assert worker.enrich_candidates(session, cutoff, 2, {"trusted"}) == [big_old.id, stale.id]
    for left_out in (single, outside, done, imported):
        assert left_out.id not in got
    assert imported.id in worker.enrich_candidates(session, cutoff, 10)  # no registry given


def test_the_cycle_deadline_is_read_from_the_environment_and_must_be_positive() -> None:
    from now.config import Settings

    assert Settings.from_env({}).cycle_deadline_s == 38 * 60
    assert Settings.from_env({"NOW_CYCLE_DEADLINE_S": "900"}).cycle_deadline_s == 900
    for bad in ("0", "-5", "soon", "nan", "inf", "-inf", "240"):  # 240: clustering would never run
        with pytest.raises(ValueError):
            Settings.from_env({"NOW_CYCLE_DEADLINE_S": bad})


def test_other_numeric_settings_reject_values_that_would_break_a_cycle() -> None:
    from now.config import Settings

    for name, bad in [
        ("NOW_ENRICH_LIMIT", "-1"),
        ("NOW_DOMAIN_INTERVAL_S", "-1"),
        ("NOW_DOMAIN_INTERVAL_S", "nan"),
        ("NOW_DOMAIN_INTERVAL_S", "inf"),
    ]:
        with pytest.raises(ValueError):
            Settings.from_env({name: bad})
    assert Settings.from_env({"NOW_ENRICH_LIMIT": "0"}).enrich_limit == 0
    assert Settings.from_env({"NOW_DOMAIN_INTERVAL_S": "0"}).domain_interval_s == 0


def test_the_number_of_feeds_fetched_at_once_is_read_from_the_environment() -> None:
    from now.config import Settings

    assert Settings.from_env({}).fetch_workers == 8
    assert Settings.from_env({"NOW_FETCH_WORKERS": "3"}).fetch_workers == 3
    assert Settings.from_env({"NOW_FETCH_WORKERS": "0"}).fetch_workers == 1  # never zero threads
