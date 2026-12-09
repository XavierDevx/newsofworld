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
