"""Writes the context dossiers as the static JSON the site reads.

    python -m now.context_export ../context/dossiers ../frontend/public/context

Only dossiers whose links a person has opened and that name a licence are written. `--drafts` writes
all of them, marked, for `npm run dev`: never commit that; `npm run build` refuses it.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from now.context import Dossier, load_dossier, publishable, reviewed_links, unwritten

_FILE_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _draft(d: Dossier) -> bool:
    """What `npm run build` refuses: a link nobody opened, or a line nobody wrote."""
    return not reviewed_links(d) or unwritten(d)


def export(src: Path, out: Path, drafts: bool = False) -> list[str]:
    """Returns the ids written. Raises OSError or ValueError before writing anything."""
    dossiers = _load(src)
    if out.is_dir() and any(out.iterdir()) and not (out / "index.json").is_file():
        raise ValueError(f"{out} is not an export folder: it has files and no index.json")
    shown = [d for d in dossiers if drafts or publishable(d)]
    shown.sort(key=lambda d: d.id)
    shown.sort(key=lambda d: d.as_of, reverse=True)
    files: dict[str, Any] = {
        "index.json": [
            {
                "id": d.id,
                "title": d.title.model_dump(),
                "as_of": d.as_of.isoformat(),
                "draft": _draft(d),
            }
            for d in shown
        ]
    }
    for d in shown:
        files[f"{d.id}.json"] = _page(d, shown)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.json"):
        if old.name not in files:
            old.unlink()
    for name, data in files.items():
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        (out / name).write_text(text, encoding="utf-8")
    return [d.id for d in shown]


def _load(src: Path) -> list[Dossier]:
    if not src.is_dir():
        raise ValueError(f"{src} is not a folder")
    dossiers = []
    names: dict[str, tuple[str, str]] = {}  # concept id -> its name and the dossier that gave it
    for path in sorted(src.glob("*.json")):
        try:
            d = load_dossier(path)
        except ValueError as exc:
            raise ValueError(f"{path.name}: {exc}") from None
        # the id is the file name in the export and part of the page's address
        if d.id != path.stem or d.id == "index" or not _FILE_ID.fullmatch(d.id):
            raise ValueError(f"{path.name}: the id is the file name, in a-z, 0-9 and hyphens")
        for c in d.concepts:
            name = f"{c.name.en} / {c.name.es}"
            known, where = names.setdefault(c.id, (name, d.id))
            if known != name:
                raise ValueError(f"concept {c.id} has two names, in {where} and in {d.id}")
        dossiers.append(d)
    return dossiers


def _page(d: Dossier, shown: list[Dossier]) -> dict[str, Any]:
    data = d.model_dump(mode="json", exclude={"rejected"})
    # what was looked at and left out is not part of the page, and neither is its evidence
    left_out = {r.event for r in d.rejected}
    data["events"] = [e for e in data["events"] if e["id"] not in left_out]
    cited = {
        ref
        for part in ("events", "relations", "positions", "concepts")
        for record in data[part]
        for ref in record["evidence"]
    }
    data["evidence"] = [e for e in data["evidence"] if e["id"] in cited]
    data["draft"] = _draft(d)
    for concept in data["concepts"]:
        concept["also_in"] = [
            {"id": other.id, "title": other.title.model_dump()}
            for other in shown
            if other.id != d.id and any(c.id == concept["id"] for c in other.concepts)
        ]
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m now.context_export", description="Export context dossiers for the site."
    )
    parser.add_argument("src", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--drafts", action="store_true", help="also unreviewed, for a preview")
    args = parser.parse_args(argv)
    try:
        written = export(args.src, args.out, args.drafts)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"{len(written)} dossiers written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
