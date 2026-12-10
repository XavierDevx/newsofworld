"""Delete what the database holds from sources that are no longer in sources.yaml (Task 28).

Usage:
  python scripts/purge_sources.py SOURCE_ID [SOURCE_ID ...]           count only (dry run)
  python scripts/purge_sources.py --apply SOURCE_ID [SOURCE_ID ...]   delete

It refuses an id that is still in the registry. DATABASE_URL must be the direct Neon URL.
"""

import sys
from pathlib import Path

from sqlalchemy.orm import Session

from now.db import get_engine
from now.purge import purge_sources
from now.registry import load_registry

REGISTRY = Path(__file__).resolve().parents[2] / "sources" / "sources.yaml"


def main(argv: list[str]) -> int:
    apply = "--apply" in argv
    ids = [a for a in argv if not a.startswith("--")]
    if not ids:
        print(__doc__)
        return 2
    live = {e.id for e in load_registry(REGISTRY)} & set(ids)
    if live:
        print(f"refused: still in the registry: {sorted(live)}")
        return 2
    with Session(get_engine()) as s:
        r = purge_sources(s, ids, apply=apply)
    print(("deleted" if apply else "would delete (dry run)") + f": {r}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
