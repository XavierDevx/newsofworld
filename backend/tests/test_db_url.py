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
