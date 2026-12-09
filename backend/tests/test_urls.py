import pytest

from now.urls import canonicalize_url


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://x.com/a/?utm_source=t&fbclid=1", "https://x.com/a"),
        ("https://x.com/amp/a", "https://x.com/a"),
        ("https://x.com/a/amp", "https://x.com/a"),
        ("https://amp.x.com/a", "https://x.com/a"),
        ("HTTP://X.com/a#frag", "https://x.com/a"),
        ("https://x.com/a?id=7&b=2", "https://x.com/a?b=2&id=7"),
        ("https://x.com/a?id=7&utm_medium=email", "https://x.com/a?id=7"),
        ("https://x.com/", "https://x.com/"),
    ],
)
def test_canonicalize_url(raw: str, expected: str) -> None:
    assert canonicalize_url(raw) == expected
