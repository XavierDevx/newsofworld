"""The job that publishes the site: off until Javier turns it on, and it keeps nothing."""

import re
from pathlib import Path
from typing import Any

import yaml

PATH = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "publish.yml"


def workflow() -> dict[str, Any]:
    return yaml.safe_load(PATH.read_text(encoding="utf-8"))


def steps() -> list[dict[str, Any]]:
    return workflow()["jobs"]["publish"]["steps"]


def test_it_runs_only_when_turned_on_and_only_from_main() -> None:
    condition = workflow()["jobs"]["publish"]["if"]
    assert "vars.NOW_PUBLISH == 'true'" in condition
    assert "github.ref == 'refs/heads/main'" in condition and "||" not in condition


def test_every_action_is_pinned_by_commit() -> None:
    used = [s["uses"] for s in steps() if "uses" in s]
    assert used and all(re.fullmatch(r"actions/[\w-]+@[0-9a-f]{40}", u) for u in used)


def test_nothing_is_kept_on_the_runner_side() -> None:
    text = PATH.read_text(encoding="utf-8")
    assert "upload-artifact" not in text and "actions/cache" not in text and "cache:" not in text


def test_a_running_publish_is_never_cut() -> None:
    assert workflow()["concurrency"]["cancel-in-progress"] is False
    assert workflow()["jobs"]["publish"]["timeout-minutes"] <= 20


def test_only_the_deploy_step_sees_the_secrets() -> None:
    with_secrets = [s.get("name") for s in steps() if "secrets." in str(s)]
    assert with_secrets == ["Deploy"]


def test_no_input_or_variable_is_written_into_a_command() -> None:
    assert not [s for s in steps() if "${{" in s.get("run", "")]
