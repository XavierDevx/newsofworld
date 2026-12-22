"""Delete what the database holds from sources that are no longer in sources.yaml (Task 28).

Usage:
  python scripts/purge_sources.py SOURCE_ID [SOURCE_ID ...]           count only (dry run)
  python scripts/purge_sources.py --apply SOURCE_ID [SOURCE_ID ...]   delete

It refuses an id that is still in the registry (update your checkout first) and refuses to delete
while a worker cycle runs. The dry run reports `stories_newly_expired`: stories of other outlets
that retention would delete once these articles are gone (NOW_RETENTION is read if set).
The public copy in D1 keeps the text until the next publish (docs/deployment.md).
DATABASE_URL must be the direct Neon URL.
"""

import os
import sys
from pathlib import Path

from sqlalchemy.orm import Session

from now.db import get_engine
from now.purge import CycleRunning, purge_between_cycles, purge_sources
from now.registry import load_registry
from now.retention import DEFAULT_RULES, parse_rules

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
    text = (os.environ.get("NOW_RETENTION") or "").strip()
    rules = parse_rules(text) if text else DEFAULT_RULES
    if apply:
        try:
            r = purge_between_cycles(get_engine(), ids, rules)
        except CycleRunning:
            print("refused: a worker cycle is running, try again when it has finished")
            return 1
    else:
        with Session(get_engine()) as s:
            r = purge_sources(s, ids, apply=False, rules=rules)
    if r.unknown:
        print(f"warning: no source with these ids in the database: {r.unknown}")
    print(("deleted" if apply else "would delete (dry run)") + f": {r}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
