"""Task 35 T2: the Cloudflare Worker answers like the API for the same data.

The database is seeded, `build_snapshots` makes the rows publish.py would store in D1, and the
FastAPI app answers every request of CASES live. The same rows and the same requests go to
`cloudflare/worker.js` (through `cloudflare/test/conformance.mjs`, over node:sqlite), and each pair
of answers is compared: status, Content-Type, `Allow` on a 405 and the JSON body as parsed data
(key order differs by design: the rows are stored sorted). A request where the two sides differ on
purpose must be listed in `_divergences` with the exact pair of statuses and a reason; anything else
that differs fails, and so does a divergence that changed.

Python and Node meet through one JSON file in a temp directory (rows, requests): the fixture is
synthetic and never enters git. Set NOW_CONFORMANCE_FIXTURE_OUT to a path to keep a copy for
`cloudflare/seed-local.mjs` (the `wrangler dev` smoke of cloudflare/README.md).
"""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from now.api import SOURCES_PAGE_MAX, create_app
from now.ingest import ensure_source
from now.models import StorySummary
from now.publish import META_KEY, build_snapshots
from now.registry import SourceEntry
from tests.helpers import make_source
from tests.test_api import NOW, seed_story

REPO = Path(__file__).resolve().parents[2]
CONFORMANCE_JS = REPO / "cloudflare" / "test" / "conformance.mjs"
EXTRA_SOURCES = 620  # more than one page of SOURCES_PAGE_MAX, so paging past 500 is compared

SLASH = "FastAPI redirects a trailing slash (307); the Worker knows no such path (plan section 1.1)"


def _divergences(ids: dict[str, int]) -> dict[tuple[str, str], tuple[int, int, str]]:
    """(method, target) -> (FastAPI status, Worker status, why). Everything else must be equal."""
    return {
        ("GET", f"/stories/{ids['old']}"): (
            200,
            404,
            "a story outside every list is not published; the API still serves it (section 1.1)",
        ),
        ("GET", "/digest/"): (307, 404, SLASH),
        ("GET", "/stories/"): (307, 404, SLASH),
        ("GET", f"/stories/{ids['both']}/"): (307, 404, SLASH),
    }


def _node_ok() -> bool:
    node = shutil.which("node")
    if node is None:
        return False
    probe = subprocess.run(
        [node, "-e", "require('node:sqlite')"], capture_output=True, check=False, timeout=30
    )
    return probe.returncode == 0


@pytest.fixture(scope="module")
def node() -> str:
    if _node_ok():
        return shutil.which("node") or "node"
    if os.environ.get("CI"):
        pytest.fail("Node 22 or later (node:sqlite) is required by the Worker conformance test")
    pytest.skip("Node 22 or later is not installed: the Worker conformance test is skipped")


def _registry() -> list[SourceEntry]:
    reg = [
        make_source(id="gb-a", country="GB", editorial_line="Generalist", quality="high"),
        make_source(id="cl-a", country="CL", editorial_line="Chilean daily", quality="medium"),
    ]
    for i in range(EXTRA_SOURCES):
        reg.append(
            make_source(
                id=f"x-{i:04d}",
                feed_url=f"https://x{i}.example/rss.xml",
                country="US",
                name=f"X {i}",
            )
        )
    return reg


def _seed(session: Session, reg: list[SourceEntry]) -> dict[str, int]:
    for s in reg[:2]:
        ensure_source(session, s)
    session.commit()
    claim = {"article_ids": [1], "supported": True, "label": None}
    ids: dict[str, int] = {}
    both = seed_story(session, 3, ["gb-a", "cl-a"], tag="Ça va ñandú 北京", age_h=2)
    both.topic = "business"
    session.add(
        StorySummary(
            story_id=both.id,
            content_hash="h",
            summary_json={
                "claims": [{"text": "Quake — ça.", **claim}],
                "translations": {"es": {"claims": [{"text": "Sismo — ¡ya!", **claim}]}},
            },
        )
    )
    only_en = seed_story(session, 2, ["gb-a", "cl-a"], tag="en-only", age_h=3)
    only_en.topic = "tech"
    session.add(
        StorySummary(
            story_id=only_en.id,
            content_hash="h",
            summary_json={"claims": [{"text": "Only English.", **claim}]},
        )
    )
    bare = seed_story(session, 1, ["gb-a"], tag="bare", age_h=5)
    # with a wire credit, so that the field both sides must agree on is not always 0
    chile = seed_story(session, 2, ["cl-a"], tag="chile", age_h=4, agency="EFE")
    old = seed_story(session, 2, ["gb-a", "cl-a"], tag="old", age_h=24 * 20)  # outside the lists
    session.commit()
    ids.update(both=both.id, only_en=only_en.id, bare=bare.id, chile=chile.id, old=old.id)
    return ids


def _cases(snaps: dict[str, str], ids: dict[str, int]) -> list[tuple[str, str]]:
    cases: list[tuple[str, str]] = []

    def get(target: str) -> None:
        cases.append(("GET", target))

    # the lists, through the front end's own addresses (frontend/src/api.ts listPath)
    sections = ("world", "chile", "business", "tech", "health", "screen", "sport")
    for section in sections:
        base = "" if section == "world" else f"section={section}"
        get("/digest" + (f"?{base}" if base else ""))
        get("/digest?" + "&".join(p for p in (base, "sort=recent") if p))
        get("/stories" + (f"?{base}" if base else ""))
    get("/digest?section=world&sort=trend")
    # every listed story, both languages, plus the unlisted one (a divergence below)
    listed = sorted(
        {
            s["id"]
            for k, v in snaps.items()
            if k.startswith("list:")
            for s in json.loads(v)["stories"]
        }
    )
    assert len(listed) == 4, listed
    for story_id in listed:
        get(f"/stories/{story_id}")
        get(f"/stories/{story_id}?lang=es")
        get(f"/stories/{story_id}?lang=en")
    get(f"/stories/{ids['old']}")
    # ids: missing, and every way pydantic reads (or refuses) an integer
    both = ids["both"]
    for bad in ("999", "0", "-1", "2147483648", "2147483647", "abc", "", "1.5", "1__0"):
        get(f"/stories/{bad}" if bad else "/stories/%20")
    for odd in (f"0{both}", f"%2B{both}", f"%20{both}", f"{both}.0", f"{both}%20"):
        get(f"/stories/{odd}")
    get(f"/stories/{both}?lang=fr")
    get(f"/stories/{both}?lang=ES")
    get(f"/stories/{both}?lang=")
    get(f"/stories/{both}?lang=en&lang=es")
    get("/stories/0?lang=fr")  # two errors, path first
    # bad parameters on the lists
    get("/digest?section=moon")
    get("/digest?sort=hot")
    get("/digest?section=moon&sort=hot")
    get("/digest?section=chile&section=tech")
    get("/digest?section=chile&section=moon")
    get("/digest?SECTION=chile")  # parameter names are case-sensitive: ignored
    get("/digest?unknown=1")
    get("/stories?section=moon")
    get("/stories?sort=hot")
    # /sources, including paging past the 500 of one page
    get("/sources")
    for q in (
        "limit=500&offset=0",
        "limit=500&offset=500",
        "limit=500&offset=619",
        "limit=50&offset=100",
        "limit=1&offset=0",
        "limit=1&offset=621",
        "limit=1&offset=622",
        "limit=100&offset=550",
        "offset=600",
        "offset=1000",
        "limit=%2B7&offset=%203",
        "limit=5.0&offset=0.0",
        "limit=1_0",
        "limit=0",
        "limit=501",
        "limit=-1",
        "limit=abc",
        "limit=",
        "offset=-1",
        "offset=abc",
        "limit=0&offset=-1",
        "limit=50&limit=2",
    ):
        get(f"/sources?{q}")
    # anything else both sides know
    get("/")
    get("/nothing-here")
    get("/digest/")
    get("/stories/")
    get(f"/stories/{ids['both']}/")
    get("/sources/opml")  # a POST-only route: 405 with Allow: POST on both sides
    cases.append(("POST", "/digest"))
    cases.append(("POST", "/stories/1"))
    cases.append(("POST", "/sources"))
    cases.append(("PUT", "/digest"))
    cases.append(("DELETE", "/sources"))
    return cases


def _live(engine: Engine, reg: list[SourceEntry]) -> TestClient:
    app = create_app(engine, reg, now=lambda: NOW, cache_ttl_s=0.0)
    return TestClient(app, follow_redirects=False)


def _worker_answers(node: str, fixture: dict[str, Any], tmp: Path) -> list[dict[str, Any]]:
    path = tmp / "fixture.json"
    path.write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
    kept = os.environ.get("NOW_CONFORMANCE_FIXTURE_OUT")
    if kept:
        Path(kept).write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
    run = subprocess.run(
        [node, str(CONFORMANCE_JS), str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
        cwd=REPO / "cloudflare",
    )
    assert run.returncode == 0, f"conformance.mjs failed:\n{run.stderr}"
    answers = json.loads(run.stdout)
    assert isinstance(answers, list)
    return answers


def _describe(case: tuple[str, str], api: Any, worker: dict[str, Any]) -> str:
    return (
        f"{case[0]} {case[1]}\n  FastAPI {api.status_code}: {api.text[:300]}\n"
        f"  Worker  {worker['status']}: {worker['body'][:300]}"
    )


def test_the_worker_answers_like_the_api(
    node: str, engine: Engine, session: Session, tmp_path: Path
) -> None:
    reg = _registry()
    ids = _seed(session, reg)
    snaps = build_snapshots(engine, reg, NOW)
    assert json.loads(snaps["sources"])["total"] == len(reg) > SOURCES_PAGE_MAX
    rows = {**snaps, META_KEY: NOW.isoformat()}
    assert json.loads(snaps[f"story:{ids['chile']}:en"])["wire_outlet_count"] == 1
    cases = _cases(snaps, ids)
    fixture = {
        "rows": rows,
        "cases": [{"method": m, "target": t} for m, t in cases],
    }
    answers = _worker_answers(node, fixture, tmp_path)
    assert len(answers) == len(cases) >= 90  # the comparison cannot pass by comparing nothing

    live = _live(engine, reg)
    divergences = _divergences(ids)
    seen_diverged: set[tuple[str, str]] = set()
    statuses: dict[int, int] = {}
    problems: list[str] = []
    for case, worker in zip(cases, answers, strict=True):
        api = live.request(case[0], case[1])
        statuses[api.status_code] = statuses.get(api.status_code, 0) + 1
        here = _describe(case, api, worker)
        if case in divergences:
            seen_diverged.add(case)
            api_status, worker_status, why = divergences[case]
            if (api.status_code, worker["status"]) != (api_status, worker_status):
                problems.append(f"known divergence changed ({why}):\n{here}")
            continue
        if worker["status"] != api.status_code:
            problems.append(f"status differs:\n{here}")
        elif worker["headers"].get("content-type") != api.headers.get("content-type"):
            problems.append(f"Content-Type differs:\n{here}")
        elif api.status_code == 405 and worker["headers"].get("allow") != api.headers.get("allow"):
            problems.append(f"Allow differs:\n{here}")
        elif json.loads(worker["body"]) != api.json():
            problems.append(f"body differs:\n{here}")
        elif (
            api.status_code == 200
            and case[1].split("?")[0] != "/sources"
            and worker["headers"].get("x-snapshot-published") != NOW.isoformat()
        ):
            problems.append(f"X-Snapshot-Published is missing or wrong:\n{here}")
    assert not problems, f"{len(problems)} of {len(cases)} requests differ:\n" + "\n".join(problems)
    assert seen_diverged == set(divergences), "a divergence is listed but never requested"
    # the run really covered success, a missing story and validation errors
    assert {200, 404, 405, 422} <= set(statuses), statuses
