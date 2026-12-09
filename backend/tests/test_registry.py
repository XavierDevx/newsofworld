from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from now.registry import SourceEntry, load_registry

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
