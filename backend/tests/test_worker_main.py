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
