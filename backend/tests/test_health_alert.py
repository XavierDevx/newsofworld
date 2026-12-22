"""Task 41: the health alert, with a fake transport (no network)."""

import importlib.util
import json
import re
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "health_alert", ROOT / "backend" / "scripts" / "health_alert.py"
)
assert _spec and _spec.loader
alert = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(alert)

NOW = datetime(2027, 1, 10, 15, 0, tzinfo=UTC)
ENV = {"GITHUB_REPOSITORY": "o/r", "GITHUB_TOKEN": "t", "GITHUB_EVENT_NAME": "schedule"}
OK = (200, '{"status":"ok"}')


def stamp(hours_ago: float) -> str:
    return (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Fake:
    """health answer, worker runs as (hours ago, cycle conclusion), hours since the last alert."""

    def __init__(self, health=OK, runs=((1, "success"),), alerted=None):
        self.health, self.runs, self.alerted = health, runs, alerted
        self.calls: list[str] = []

    def __call__(self, url, headers):
        self.calls.append(url)
        if url == alert.HEALTH_URL:
            assert "Authorization" not in headers  # the token goes to GitHub only
            if isinstance(self.health, Exception):
                raise self.health
            return self.health
        assert url.startswith("https://api.github.com/repos/o/r/actions/")
        if "workflows/worker.yml/runs" in url:
            found = [{"id": i, "created_at": stamp(h)} for i, (h, _) in enumerate(self.runs)]
        elif "workflows/health.yml/runs" in url:
            found = [] if self.alerted is None else [{"created_at": stamp(self.alerted)}]
        else:
            run_id = int(re.search(r"runs/(\d+)/jobs", url)[1])
            jobs = [
                {"name": "gate", "conclusion": "success"},
                {"name": "cycle", "conclusion": self.runs[run_id][1]},
            ]
            return 200, json.dumps({"jobs": jobs})
        return 200, json.dumps({"workflow_runs": found})


def run(fake, env=ENV, now=NOW):
    return alert.run(env, fake, now, sleep=lambda _: None)


def test_healthy():
    assert run(Fake()) == 0


@pytest.mark.parametrize(
    "health",
    [
        (503, '{"status":"stale"}'),
        (503, '{"status":"unavailable"}'),
        (503, '{"status":"empty"}'),  # after the first publish deadline
        (200, "<html>"),
        (500, "[]"),
        TimeoutError(),
    ],
)
def test_bad_health_fails_after_retries(health):
    fake = Fake(health=health)
    assert run(fake) == 1
    assert fake.calls.count(alert.HEALTH_URL) == 3


def test_empty_is_expected_before_the_first_publish():
    fake = Fake(health=(503, '{"status":"empty"}'))
    before = datetime(2027, 1, 1, 15, 0, tzinfo=UTC)
    assert (
        alert.check_health(
            fake,
            alert.HEALTH_URL,
            before,
            alert.parse_time(alert.FIRST_PUBLISH_BY),
            sleep=lambda _: None,
        )
        is None
    )
    later = ENV | {"NOW_FIRST_PUBLISH_BY": "2027-02-01T00:00:00"}
    assert run(fake, later) == 0


def test_one_blip_is_not_an_alert():
    answers = iter([(503, '{"status":"stale"}'), OK])
    by = alert.parse_time(alert.FIRST_PUBLISH_BY)
    assert (
        alert.check_health(
            lambda *_: next(answers), alert.HEALTH_URL, NOW, by, sleep=lambda _: None
        )
        is None
    )


def test_skipped_cycles_do_not_count_as_success():
    skipped = ((1, "skipped"), (2, "skipped"), (12, "success"))
    assert run(Fake(runs=skipped)) == 1
    assert run(Fake(runs=((1, "skipped"), (2, "success")))) == 0


def test_no_runs_or_only_old_runs():
    assert run(Fake(runs=())) == 1
    fake = Fake(runs=((30, "success"),))
    assert run(fake) == 1
    assert not any("/jobs" in url for url in fake.calls)


def test_the_quiet_window_does_not_count():
    now = datetime(2027, 1, 10, 11, 0, tzinfo=UTC)
    last = datetime(2027, 1, 10, 2, 17, tzinfo=UTC)
    quiet = alert.quiet_hours("")
    assert alert.awake_hours(last, now, quiet) == pytest.approx(43 / 60 + 1)
    assert alert.awake_hours(last, now, set()) == pytest.approx(8 + 43 / 60)


def test_unreadable_worker_history_is_a_problem():
    def fetch(url, headers):
        return OK if url == alert.HEALTH_URL else (403, "{}")

    assert run(fetch) == 1


def test_a_persistent_failure_mails_once_a_day(capsys):
    broken = {"health": (503, '{"status":"stale"}')}
    assert run(Fake(**broken, alerted=3)) == 0
    assert "::warning::" in capsys.readouterr().out
    assert run(Fake(**broken, alerted=24)) == 1
    assert run(Fake(**broken, alerted=3), ENV | {"GITHUB_EVENT_NAME": "workflow_dispatch"}) == 1


@pytest.mark.parametrize("setting", ["", "3-10", "22-6", "5-5", "off", "junk", "08-09", "0-24"])
def test_quiet_hours_reads_like_the_worker_gate(setting):
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("no bash")
    workflow = (ROOT / ".github" / "workflows" / "worker.yml").read_text()
    script = workflow.split("        run: |\n", 1)[1].split("\n  cycle:", 1)[0]
    skipped = set()
    for hour in range(24):
        fixed = script.replace("hour=$((10#$(date -u +%H)))", f"hour={hour}")
        out = subprocess.run(
            [bash, "-e", "-c", fixed],
            env={"QUIET": setting, "GITHUB_OUTPUT": "/dev/stdout"},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        if "skip=true" in out.splitlines():
            skipped.add(hour)
    assert alert.quiet_hours(setting) == skipped


def test_the_workflows_still_match_what_the_check_reads():
    worker = (ROOT / ".github" / "workflows" / "worker.yml").read_text()
    assert re.search(r"^  cycle:$", worker, re.MULTILINE)  # the job name check_worker looks for
    assert not re.search(r"^  cycle:\n(?:    .*\n)*?    name:", worker, re.MULTILINE)
    health = (ROOT / ".github" / "workflows" / "health.yml").read_text()
    assert "secrets." not in health
    assert all(re.search(r"@[0-9a-f]{40} ", u) for u in re.findall(r"uses: .*", health))
