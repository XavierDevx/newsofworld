"""Health alert (Task 41): exit 1 when the site or the worker is broken, so GitHub mails the failure.

Run by .github/workflows/health.yml. Standard library only: nothing is installed. It reads the
public /health of the Cloudflare Worker and, with the workflow's GITHUB_TOKEN (actions: read), the
run history of worker.yml and of health.yml. No other secret, no database.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

HEALTH_URL = "https://now-api.newsofworld.workers.dev/health"
# Until this moment /health "empty" is expected (nothing published before the Neon reset of
# 2027-01-01). After it, "empty" is a fault: never published, or the snapshot was lost.
FIRST_PUBLISH_BY = "2027-01-02T12:00:00+00:00"
WORKER_HOURS = 5.0  # hours outside the quiet window without a real cycle that succeeded
REMIND_AFTER = timedelta(hours=23)  # a persistent failure fails (mails) once in this long
AGENT = "now-health-alert"

# (url, headers) -> (HTTP status, body); raises OSError when there is no answer
Fetch = Callable[[str, Mapping[str, str]], tuple[int, str]]


def http_fetch(url: str, headers: Mapping[str, str]) -> tuple[int, str]:
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, **headers})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", "replace")


def check_health(
    fetch: Fetch,
    url: str,
    now: datetime,
    first_publish_by: datetime,
    sleep: Callable[[float], None] = time.sleep,
    attempts: int = 3,
) -> str | None:
    """None when healthy, else what is wrong. Tried a few times: one blip is not an alert."""
    problem = ""
    for attempt in range(attempts):
        if attempt:
            sleep(30)
        try:
            code, body = fetch(url, {})
        except OSError as exc:
            problem = f"/health did not answer ({type(exc).__name__})"
            continue
        try:
            status = json.loads(body)["status"]
        except (ValueError, KeyError, TypeError):
            status = None
        if code == 200 and status == "ok":
            return None
        if code == 503 and status == "empty" and now < first_publish_by:
            return None
        word = status if status in ("ok", "empty", "stale", "unavailable") else "unreadable"
        problem = f"/health answered {code} with status {word}"
    return problem


def quiet_hours(setting: str) -> set[int]:
    """The UTC hours worker.yml skips. Same reading as its gate job: unset is "3-10", end excluded,
    wraps around midnight, and anything that is not "start-end" skips nothing."""
    match = re.fullmatch(r"([0-9]{1,2})-([0-9]{1,2})", setting or "3-10")
    if not match:
        return set()
    start, end = int(match[1]), int(match[2])
    if start < end:
        return {h for h in range(24) if start <= h < end}
    return {h for h in range(24) if h >= start or h < end}


def awake_hours(since: datetime, now: datetime, quiet: set[int]) -> float:
    """Hours between the two moments that fall outside the quiet hours."""
    total = 0.0
    # anything older than a week is over any sensible limit: do not walk years of hours
    at = max(since, now - timedelta(days=7)).astimezone(UTC)
    while at < now:
        following = at.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        if at.hour not in quiet:
            total += (min(following, now) - at).total_seconds() / 3600
        at = following
    return total


def parse_time(text: str) -> datetime:
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


class Api:
    def __init__(self, fetch: Fetch, base: str, repository: str, token: str) -> None:
        self.fetch = fetch
        self.root = f"{base}/repos/{repository}/actions"
        self.headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
        }

    def get(self, path: str) -> dict[str, Any]:
        code, body = self.fetch(f"{self.root}/{path}", self.headers)
        if code != 200:
            raise OSError(f"GitHub API answered {code}")
        answer: dict[str, Any] = json.loads(body)
        return answer


def check_worker(api: Api, now: datetime, quiet: set[int], limit: float) -> str | None:
    """None when a cycle really ran and succeeded recently enough. A run the quiet-hours gate
    skipped is also "success" for GitHub, so the conclusion of the `cycle` job is what counts.
    A cycle that fails (all feeds down, most summaries failed, a stage error) is a red run, so
    "no success for a while" covers a worker that is broken as well as one that does not run."""
    if len(quiet) == 24:
        return "NOW_QUIET_UTC covers the whole day: the worker never runs"
    try:
        runs = api.get("workflows/worker.yml/runs?branch=main&status=success&per_page=100")
        for run in runs["workflow_runs"]:
            if awake_hours(parse_time(run["created_at"]), now, quiet) > limit:
                break
            jobs = api.get(f"runs/{int(run['id'])}/jobs")["jobs"]
            if any(j["name"] == "cycle" and j["conclusion"] == "success" for j in jobs):
                return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return f"could not read the worker runs ({type(exc).__name__})"
    return f"no successful worker cycle in the last {limit:g} hours outside the quiet window"


def alerted_recently(api: Api, now: datetime) -> bool:
    """Whether a scheduled run of this check already failed inside REMIND_AFTER. A manual run
    does not count (testing must not silence the real alert). Unknown means no: better to repeat."""
    try:
        runs = api.get(
            "workflows/health.yml/runs?branch=main&event=schedule&status=failure&per_page=1"
        )["workflow_runs"]
        return bool(runs) and now - parse_time(runs[0]["created_at"]) < REMIND_AFTER
    except (OSError, ValueError, KeyError, TypeError):
        return False


def run(
    env: Mapping[str, str],
    fetch: Fetch = http_fetch,
    now: datetime | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    now = now or datetime.now(UTC)
    api = Api(
        fetch,
        env.get("GITHUB_API_URL") or "https://api.github.com",
        env["GITHUB_REPOSITORY"],
        env["GITHUB_TOKEN"],
    )
    # a mistyped variable raises: the run goes red and says so in its log
    first_publish_by = parse_time(env.get("NOW_FIRST_PUBLISH_BY") or FIRST_PUBLISH_BY)
    limit = float(env.get("NOW_ALERT_WORKER_HOURS") or WORKER_HOURS)
    quiet = quiet_hours(env.get("NOW_QUIET_UTC", ""))
    problems = [
        p
        for p in (
            check_health(fetch, HEALTH_URL, now, first_publish_by, sleep),
            check_worker(api, now, quiet, limit),
        )
        if p
    ]
    if not problems:
        print("healthy")
        return 0
    repeat = env.get("GITHUB_EVENT_NAME") == "schedule" and alerted_recently(api, now)
    level = "warning" if repeat else "error"
    for problem in problems:
        print(f"::{level}::{problem}")
    if repeat:
        print(
            "still broken; an alert was already sent in the last 23 hours, so this run stays green"
        )
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(run(os.environ))
