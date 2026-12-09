import pytest

from now.db import normalize_url


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        # what Neon, Fly and Heroku-style hosts hand out
        ("postgresql://u:p@h/db?sslmode=require", "postgresql+psycopg://u:p@h/db?sslmode=require"),
        ("postgres://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        # already explicit: untouched
        ("postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ],
)
def test_postgres_urls_use_the_installed_psycopg_driver(given: str, expected: str) -> None:
    assert normalize_url(given) == expected


def test_a_password_that_contains_the_scheme_is_not_rewritten() -> None:
    url = "postgresql://u:postgres://x@h/db"
    assert normalize_url(url) == "postgresql+psycopg://u:postgres://x@h/db"


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("POSTGRESQL://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("Postgres://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("postgresql+psycopg2://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        # a pasted secret often carries stray whitespace
        ("  postgresql://u:p@h/db\n", "postgresql+psycopg://u:p@h/db"),
        # other drivers are not ours to rewrite
        ("postgresql+asyncpg://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        ("sqlite:///x.db", "sqlite:///x.db"),
    ],
)
def test_scheme_is_matched_loosely_and_surrounding_whitespace_dropped(
    given: str, expected: str
) -> None:
    assert normalize_url(given) == expected


def test_the_direct_url_wins_over_the_pooled_one() -> None:
    """`neon env pull` writes both; the worker's advisory lock and the migrations need a session."""
    from now.db import url_from_env

    both = {
        "DATABASE_URL": "postgresql://pooled-pooler/db",
        "DATABASE_URL_UNPOOLED": "postgresql://direct/db",
    }
    assert url_from_env(both) == "postgresql://direct/db"
    assert url_from_env({"DATABASE_URL": "postgresql://only/db"}) == "postgresql://only/db"
    # empty counts as unset, in either variable
    assert url_from_env({**both, "DATABASE_URL_UNPOOLED": ""}) == "postgresql://pooled-pooler/db"
    assert url_from_env({"DATABASE_URL": "  ", "DATABASE_URL_UNPOOLED": ""}) is None
    assert url_from_env({}) is None


def test_settings_follow_the_same_rule() -> None:
    from now.config import Settings

    settings = Settings.from_env(
        {"DATABASE_URL": "postgresql://p-pooler/db", "DATABASE_URL_UNPOOLED": "postgresql://d/db"}
    )
    assert settings.database_url == "postgresql://d/db"
