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


def test_the_enrich_slots_go_to_the_stories_with_most_articles(session: object) -> None:
    """With more stories than slots, a story many outlets cover is not left without a summary
    because single-article stories arrived later."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy.orm import Session

    from now.models import Story

    assert isinstance(session, Session)
    now = datetime.now(UTC)
    big_old = Story(article_count=5, last_published_at=now - timedelta(hours=60))
    mid = Story(article_count=2, last_published_at=now - timedelta(hours=10))
    singles = [
        Story(article_count=1, last_published_at=now - timedelta(hours=h)) for h in (1, 2, 3)
    ]
    outside = Story(article_count=9, last_published_at=now - timedelta(hours=200))
    session.add_all([big_old, mid, outside, *singles])
    session.commit()
    cutoff = now - timedelta(hours=72)
    assert worker.enrich_candidates(session, cutoff, 3) == [big_old.id, mid.id, singles[0].id]
    assert worker.enrich_candidates(session, cutoff, 10)[-1] == singles[2].id
    assert outside.id not in worker.enrich_candidates(session, cutoff, 10)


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
