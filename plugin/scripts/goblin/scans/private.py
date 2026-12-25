"""Tell the owner of a public repo about a hole, and nobody else.

A public repo's issues, its runs and their logs are open to everyone. GitHub's code
scanning alerts are not: only people who can change the repo can list them. So a hole
becomes one of those, on the main branch, where no pull request can show it.
"""

import base64
import gzip
import json
import re
import time
from collections.abc import Callable
from http import HTTPStatus
from typing import Any

from goblin.github.client import Client, GitHubError, HelperError, pick
from goblin.github.pages import read_all
from goblin.scans.filing import Draft, choose

TOOL = "App Goblin"
CATEGORY = "app-goblin/{}"
OURS = re.compile(CATEGORY.format("([0-9a-f]{16})"))
# GitHub shows critical, high, medium or low by these numbers.
SCORES = {"critical": "9.5", "high": "8.0", "medium": "5.5", "low": "2.0"}
TRIES, SECONDS = 10, 3
WAITS = (
    "Nothing gets built until you say yes. Dismiss this when it's fixed, or as a false "
    "positive if it's wrong, and no scan brings it back. The repo is public, so don't "
    "describe it in an issue before it's fixed."
)
# A report with nothing in it, which makes no alert.
QUIET = {
    "tool": {"driver": {"name": TOOL}},
    "automationDetails": {"id": f"{CATEGORY.format('quiet')}/"},
    "results": [],
}
# Anyone can read this, so it can't say that there was something to save.
UNAVAILABLE = (
    "GitHub's code scanning can't be used here, and a public repo has no other "
    "private place for what the security scan finds. Look in the repo's settings, "
    "under Advanced Security."
)


class NoPrivatePlaceError(HelperError):
    """There's nowhere to put a hole that only the owner can read."""

    def __init__(self) -> None:
        """Say so in the same words, whether there was a hole or not."""
        super().__init__(UNAVAILABLE)


def told_before(client: Client, repo: str) -> dict[str, Any]:
    """Return the alerts from earlier scans, open and closed, by fingerprint.

    Raises:
        NoPrivatePlaceError: Code scanning is off, or GitHub failed.
    """
    path = f"/repos/{repo}/code-scanning/alerts"
    try:
        alerts = read_all(client, path, tool_name=TOOL)
    except GitHubError as error:
        # This is also what a repo says that never had a scan.
        if error.status == HTTPStatus.NOT_FOUND:
            return {}
        raise NoPrivatePlaceError from error
    found = {}
    for alert in alerts:
        if ours := OURS.match(alert["most_recent_instance"]["category"] or ""):
            found[ours[1]] = alert
    return found


def known_alerts(client: Client, repo: str) -> list[dict[str, str]]:
    """Say what earlier scans told the owner, so that the next one leaves it out."""
    return [
        {
            "title": alert["rule"]["description"],
            "state": alert["state"],
            "body": alert["most_recent_instance"]["location"]["path"],
        }
        for alert in told_before(client, repo).values()
    ]


def tell_owner(
    client: Client,
    repo: str,
    where: tuple[str, str],
    drafts: list[Draft],
    wait: Callable[[float], None] = time.sleep,
) -> None:
    """Save the worst of what's new as alerts, up to the most for one scan.

    A quiet week sends a report too. If only a hole did, a failed save would tell
    everybody that there is one.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        where: The commit that was scanned, and the full name of its branch.
        drafts: What was found.
        wait: Lets some seconds pass.

    Raises:
        NoPrivatePlaceError: Nothing was saved.
    """
    chosen = choose(drafts, told_before(client, repo).keys()).drafts
    commit, branch = where
    content = {
        "commit_sha": commit,
        "ref": branch,
        "tool_name": TOOL,
        "sarif": pack({"version": "2.1.0", "runs": [QUIET, *map(describe, chosen)]}),
    }
    path = f"/repos/{repo}/code-scanning/sarifs"
    try:
        saved = pick(client.request("POST", path, content), "id")["id"]
        status = _follow(client, f"{path}/{saved}", wait)
    except GitHubError as error:
        raise NoPrivatePlaceError from error
    if status != "complete":
        raise NoPrivatePlaceError


def _follow(client: Client, path: str, wait: Callable[[float], None]) -> str:
    """Ask what became of a report until GitHub has read it."""
    status = "pending"
    for _ in range(TRIES):
        answer = pick(client.request("GET", path), "processing_status")
        status = str(answer["processing_status"])
        if status != "pending":
            break
        wait(SECONDS)
    return status


def pack(report: dict[str, Any]) -> str:
    """Write a report the way GitHub takes it."""
    return base64.b64encode(gzip.compress(json.dumps(report).encode())).decode()


def describe(draft: Draft) -> dict[str, Any]:
    """Write one alert.

    Each has a category of its own. In a shared one, GitHub would call a hole fixed as
    soon as a later scan doesn't mention it.
    """
    name = f"hole-{draft.fingerprint}"
    help_text = f"{draft.body} {WAITS}"
    rule = {
        "id": name,
        "shortDescription": {"text": draft.title},
        "help": {"text": help_text, "markdown": help_text},
        "properties": {
            "tags": ["security"],
            "security-severity": SCORES[draft.severity],
        },
    }
    place = {
        "artifactLocation": {"uri": draft.file},
        "region": {"startLine": draft.line},
    }
    result = {
        "ruleId": name,
        "message": {"text": draft.title},
        "locations": [{"physicalLocation": place}],
        "partialFingerprints": {"primaryLocationLineHash": draft.fingerprint},
    }
    return {
        "tool": {"driver": {"name": TOOL, "rules": [rule]}},
        "automationDetails": {"id": f"{CATEGORY.format(draft.fingerprint)}/"},
        "results": [result],
    }
