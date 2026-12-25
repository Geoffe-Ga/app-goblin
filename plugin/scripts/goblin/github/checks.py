"""Read the checks on one exact commit, and the log of a job that failed."""

import argparse
import re
from typing import Any

from goblin.github.client import Client, HelperError, pick
from goblin.github.commands import add_command, full_commit, number
from goblin.github.pages import read_all
from goblin.safety.secrets import hide

NONE, PENDING, PASSED, FAILED = "none", "pending", "passed", "failed"
SKIPPED = "skipped"
# Every other result fails, so a word GitHub adds later can't pass by accident.
STATES = {
    "success": PASSED,
    "pending": PENDING,
    "skipped": SKIPPED,
    "neutral": SKIPPED,
}

LAST_LINES = 200
# The time that GitHub puts before each line, and the codes for colors.
CLUTTER = re.compile(
    r"^\ufeff?(?:\d{4}-\d\d-\d\dT[\d:.]+Z ?)?|\x1b\[[0-9;]*[A-Za-z]", re.MULTILINE
)
# To the end of the key, or of the log when the job died while printing it.
PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY[A-Z ]*-----.*?"
    r"(?:-----END [A-Z ]*PRIVATE KEY[A-Z ]*-----|\Z)",
    re.DOTALL,
)


class NoLogYetError(HelperError):
    """The job is still running."""

    def __init__(self, job: int) -> None:
        """Say which job."""
        super().__init__(f"Job {job} hasn't finished, so it has no log yet.")


def read_checks(client: Client, repo: str, commit: str) -> dict[str, Any]:
    """Return each check on a commit, and one state for all of them.

    The state is "none" until something has passed, failed or started. It can
    be "passed" before a slow check shows up, so a caller that needs a certain
    check has to look for its name.
    """
    path = f"/repos/{repo}/commits/{commit}"
    runs = read_all(client, f"{path}/check-runs", inside="check_runs")
    statuses = read_all(client, f"{path}/statuses")
    # GitHub keeps every status. The newest one of each name is the one it shows.
    oldest_first = sorted(statuses, key=lambda status: int(status["id"]))
    newest = {status["context"]: status for status in oldest_first}
    checks = [_from_run(run) for run in runs]
    checks += [_from_status(status) for status in newest.values()]
    return {"commit": commit, "state": _overall(checks), "checks": checks}


def read_log(client: Client, repo: str, job: int, last: int) -> dict[str, Any]:
    """Return the end of a job's log, with secrets hidden.

    Raises:
        NoLogYetError: The job is still running.
    """
    path = f"/repos/{repo}/actions/jobs/{job}"
    found = pick(
        client.request("GET", path), "name", "status", "conclusion", "head_sha"
    )
    if found["status"] != "completed":
        raise NoLogYetError(job)
    raw = client.send("GET", f"{path}/logs").raw.decode("utf-8", errors="replace")
    # Hiding comes first. The last lines alone could start halfway into a key.
    lines = hide(PRIVATE_KEY.sub("(hidden)", CLUTTER.sub("", raw))).splitlines()
    return {
        "job": job,
        "name": found["name"],
        "result": found["conclusion"],
        "commit": found["head_sha"],
        "lines": lines[-last:],
        "left_out": max(len(lines) - last, 0),
    }


def _from_run(run: Any) -> dict[str, Any]:
    """Describe a check run, which is what GitHub Actions reports."""
    parts = pick(run, "name", "status", "conclusion", "id", "html_url", "app")
    done = parts["status"] == "completed"
    return {
        "name": parts["name"],
        "state": STATES.get(parts["conclusion"], FAILED) if done else PENDING,
        "result": parts["conclusion"] if done else parts["status"],
        "by": (parts["app"] or {}).get("slug"),
        "id": parts["id"],
        "url": parts["html_url"],
    }


def _from_status(status: Any) -> dict[str, Any]:
    """Describe a commit status, the older way to report a check."""
    parts = pick(status, "context", "state", "id", "target_url", "creator")
    return {
        "name": parts["context"],
        "state": STATES.get(parts["state"], FAILED),
        "result": parts["state"],
        "by": (parts["creator"] or {}).get("login"),
        "id": parts["id"],
        "url": parts["target_url"],
    }


def _overall(checks: list[dict[str, Any]]) -> str:
    """Return the worst state. A commit where nothing passed is never a pass."""
    states = {check["state"] for check in checks}
    return next((s for s in (FAILED, PENDING, PASSED) if s in states), NONE)


def _run_list(client: Client, options: argparse.Namespace) -> Any:
    return read_checks(client, options.repo, options.commit)


def _run_log(client: Client, options: argparse.Namespace) -> Any:
    return read_log(client, options.repo, options.job, options.lines)


def add_check_commands(parser: argparse.ArgumentParser) -> None:
    """Describe the commands that read checks."""
    commands = parser.add_subparsers(required=True)
    add_command(
        commands, "list", _run_list, "say how each check on a commit is doing"
    ).add_argument("commit", type=full_commit, help="the full commit")

    log = add_command(commands, "log", _run_log, "show the end of a job's log")
    log.add_argument("job", type=number, help="the id of a check by github-actions")
    log.add_argument(
        "--lines",
        type=number,
        default=LAST_LINES,
        help="how many of the last lines to show (default: %(default)s)",
    )
