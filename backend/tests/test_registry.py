from pathlib import Path
from typing import Any, get_args
from urllib.parse import urlsplit

import pytest
from pydantic import ValidationError

from now.registry import NewsUse, SourceEntry, load_registry

ROOT = Path(__file__).resolve().parents[2]


def entry(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "bbc-world",
        "name": "BBC News World",
        "country": "GB",
        "language": "en",
        "type": "public",
        "ownership": "Public broadcaster funded by licence fee",
        "editorial_line": "Generalist, institutional impartiality charter.",
        "quality": "high",
        "provenance": "Self-description plus curator review",
        "access_policy": "link_only",
        "feed_url": "https://example.org/rss.xml",
    }
    base.update(over)
    return base


def test_registry_rejects_missing_provenance() -> None:
    data = entry()
    del data["provenance"]
    with pytest.raises(ValidationError):
        SourceEntry(**data)


def test_registry_rejects_unknown_access_policy() -> None:
    with pytest.raises(ValidationError):
        SourceEntry(**entry(access_policy="scrape_everything"))


def test_reader_licensed_requires_license_url() -> None:
    with pytest.raises(ValidationError):
        SourceEntry(**entry(access_policy="reader_licensed"))


def test_sources_yaml_loads() -> None:
    sources = load_registry(ROOT / "sources" / "sources.yaml")
    assert len(sources) >= 15
    assert len({s.id for s in sources}) == len(sources)
    assert all(s.access_policy != "reader_licensed" for s in sources)


def test_duplicate_ids_rejected(tmp_path: Path) -> None:
    f = tmp_path / "s.yaml"
    import yaml

    f.write_text(yaml.safe_dump({"sources": [entry(), entry()]}))
    with pytest.raises(ValueError, match="duplicate"):
        load_registry(f)


@pytest.mark.parametrize(
    "field,value", [("id", "a" * 65), ("country", "x" * 9), ("language", "x" * 9)]
)
def test_registry_values_must_fit_the_database_columns(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        SourceEntry(**entry(**{field: value}))


def test_a_section_feed_must_name_the_main_feed_of_its_outlet(tmp_path: Path) -> None:
    """Task 27: `outlet` is the id of another feed that is its own outlet."""
    import yaml

    f = tmp_path / "s.yaml"
    main = entry(id="main", feed_url="https://m.example/rss.xml")
    ok = entry(id="main-sci", feed_url="https://m.example/sci.xml", outlet="main")
    f.write_text(yaml.safe_dump({"sources": [main, ok]}))
    assert [e.outlet for e in load_registry(f)] == [None, "main"]
    for bad in (
        entry(id="x", feed_url="https://x.example/rss.xml", outlet="nobody"),  # no such feed
        entry(id="x", feed_url="https://x.example/rss.xml", outlet="x"),  # itself
        entry(id="x", feed_url="https://x.example/rss.xml", outlet="main-sci"),  # a section
    ):
        f.write_text(yaml.safe_dump({"sources": [main, ok, bad]}))
        with pytest.raises(ValueError, match="outlet"):
            load_registry(f)


def test_the_real_registry_marks_the_sections_of_one_outlet() -> None:
    by_id = {s.id: s for s in load_registry(ROOT / "sources" / "sources.yaml")}
    assert by_id["bbc-science"].outlet == "bbc-world"
    assert by_id["npr-science"].outlet == "npr-news"
    assert by_id["el-pais-salud"].outlet == "elpais"
    assert by_id["bbc-world"].outlet is None
    # the two editions of AS and the brands of one group are separate outlets on purpose
    assert by_id["as-chile"].outlet is None and by_id["as-es"].outlet is None
    assert "space-com" not in by_id and "live-science" not in by_id
    assert sum(1 for s in by_id.values() if s.outlet) == 9


def test_no_guardian_or_nyt_feed_is_in_the_registry() -> None:
    """Task 28 (Javier, 2026-12-10): their API terms forbid storage and AI use and the RSS terms
    were never read, so none of their feeds may come back by accident."""
    for entry in load_registry(ROOT / "sources" / "sources.yaml"):
        host = urlsplit(entry.feed_url).hostname or ""
        assert not host.endswith(("theguardian.com", "guardian.co.uk", "nytimes.com")), entry.id
        assert not entry.id.startswith(("guardian-", "nyt-")), entry.id


def test_every_shipped_feed_has_a_category() -> None:
    entries = load_registry(ROOT / "sources" / "sources.yaml")
    assert [e.id for e in entries if e.category is None] == []


def test_an_unknown_category_is_refused() -> None:
    with pytest.raises(ValidationError):
        SourceEntry(**entry(category="politica"))


def test_no_extract_is_published_until_the_terms_were_read() -> None:
    assert SourceEntry(**entry()).news_use == "title"
    with pytest.raises(ValidationError):
        SourceEntry(**entry(news_use="everything"))


def test_news_use_is_the_verdict_of_the_terms_review() -> None:
    """A verdict changed in one place only would publish against the review. The owner decided
    (2026-12-30) that no extract is published while its licence conditions are not met."""
    verdicts = {}
    for line in (ROOT / "docs/reviews/feed-terms-review.md").read_text("utf-8").splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if line.startswith("|") and len(cells) == 6 and cells[4].strip("`") in get_args(NewsUse):
            for source_id in cells[1].split(","):
                verdict = cells[4].strip("`")
                verdicts[source_id.strip()] = "title" if verdict == "extract" else verdict
    entries = load_registry(ROOT / "sources" / "sources.yaml")
    assert {e.id: e.news_use for e in entries} == verdicts
