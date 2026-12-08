"""Source registry: curated YAML contract (see sources/SCHEMA.md)."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

SourceType = Literal[
    "agency", "state", "public", "private", "partisan", "tabloid", "independent", "specialized"
]
AccessPolicy = Literal["link_only", "reader_transient", "reader_licensed"]


class SourceEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    name: str
    country: str
    language: str
    type: SourceType
    ownership: str
    editorial_line: str
    quality: Literal["high", "medium", "low"]
    provenance: str = Field(min_length=3)
    access_policy: AccessPolicy
    feed_url: str
    license_url: str | None = None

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
    return entries
