"""Source registry: curated YAML contract (see sources/SCHEMA.md)."""

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

SourceType = Literal[
    "agency", "state", "public", "private", "partisan", "tabloid", "independent", "specialized"
]
# two or more DNS labels of lower-case letters, digits and hyphens ("co.uk" still needs review:
# a public suffix cannot be told from a domain without the public suffix list)
_HOST = re.compile(
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
)
AccessPolicy = Literal["link_only", "reader_transient", "reader_licensed"]
# the filters of the news list (entry screen design, 2026-12-29), one per feed
Category = Literal[
    "chile", "mundo", "tecnologia", "salud", "deporte", "cine-tv", "videojuegos", "economia"
]
# what the publisher's feed terms let the news list show: see docs/reviews/feed-terms-review.md
NewsUse = Literal["extract", "title", "none"]


class SourceEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=64)  # sources.id is String(64)
    name: str
    country: str = Field(max_length=8)  # String(8) columns
    language: str = Field(max_length=8)
    type: SourceType
    ownership: str
    editorial_line: str
    quality: Literal["high", "medium", "low"]
    provenance: str = Field(min_length=3)
    access_policy: AccessPolicy
    feed_url: str
    license_url: str | None = None
    # Task 27: the id of the outlet's main feed when this feed is another section of the same
    # outlet (El País science -> elpais). Sections of one outlet count as one outlet and one
    # distinct source; unset means the feed is its own outlet.
    outlet: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=64)
    # hosts whose pages reader mode may fetch for this source (the host or any subdomain);
    # a feed can link to other sites, whose terms nobody reviewed
    reader_hosts: list[str] = Field(default_factory=list)
    # unset keeps the feed out of the news list
    category: Category | None = None
    # "extract" is set only after the feed's terms were read (docs/reviews/feed-terms-review.md)
    news_use: NewsUse = "title"

    @model_validator(mode="after")
    def _reader_needs_hosts(self) -> "SourceEntry":
        if self.access_policy != "link_only" and not self.reader_hosts:
            raise ValueError(f"{self.access_policy} requires reader_hosts")
        if not all(_HOST.fullmatch(h) for h in self.reader_hosts):
            raise ValueError("reader_hosts must be lower-case host names such as news.example.org")
        return self

    @model_validator(mode="after")
    def _licensed_needs_license(self) -> "SourceEntry":
        if self.access_policy == "reader_licensed" and not self.license_url:
            raise ValueError("reader_licensed requires license_url")
        return self


def load_registry(path: Path) -> list[SourceEntry]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    entries = [SourceEntry(**item) for item in raw["sources"]]
    ids = [e.id for e in entries]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"duplicate source ids: {sorted(dupes)}")
    by_id = {e.id: e for e in entries}
    for e in entries:
        if e.outlet is None:
            continue
        main = by_id.get(e.outlet)
        if main is None or main.outlet is not None or e.outlet == e.id:
            raise ValueError(
                f"{e.id}: outlet must be the id of another feed that is its own outlet, got {e.outlet!r}"
            )
    return entries


def outlet_of(entry: SourceEntry) -> str:
    """The outlet this feed belongs to: its own id unless it is a section of another feed."""
    return entry.outlet or entry.id
