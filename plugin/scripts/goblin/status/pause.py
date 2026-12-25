"""Pause an app and start it again, with one issue in its repo.

An issue is what everything that picks work can see: a thread, a scheduled scan and
the person. It needs no commit, so a protected main branch doesn't stop it.
"""

from typing import Any

from goblin.github.client import Client
from goblin.github.issues import create_issue, edit_issue, is_trusted
from goblin.github.pages import read_all
from goblin.github.repo import look_at_repo
from goblin.state.github_state import PAUSE_MARKER, is_pause_issue
from goblin.state.resume import Task
from goblin.state.steps import Step

LABEL = "paused"
TITLE = "Paused: nothing new starts here"
BODY = """\
App Goblin starts no new work in this app while this issue is open. What was
already under way gets finished, and nothing is closed or thrown away.

Close this issue to carry on, or ask App Goblin to start the app again.
"""


def pause(client: Client, repo: str) -> dict[str, Any]:
    """Stop new work in an app. Nothing that's open is closed.

    Raises:
        OutOfReachError: There is no such repo, or no access to it.
        HelperError: GitHub failed.
    """
    look_at_repo(client, repo)
    if found := read_pause(client, repo):
        return _answer(repo, paused=True, changed=False, url=found["html_url"])
    content = {"title": TITLE, "body": BODY, "labels": [LABEL]}
    issue = create_issue(client, repo, content, PAUSE_MARKER)
    if not issue["created"]:
        # The one from last time, so an app never collects a pile of them.
        again = {"state": "open", "labels": [LABEL]}
        issue = edit_issue(client, repo, issue["number"], again)
    return _answer(repo, paused=True, changed=True, url=issue["url"])


def start(client: Client, repo: str) -> dict[str, Any]:
    """Let new work begin again in an app.

    Raises:
        OutOfReachError: There is no such repo, or no access to it.
        HelperError: GitHub failed.
    """
    look_at_repo(client, repo)
    found = read_pause(client, repo)
    if not found:
        return _answer(repo, paused=False, changed=False, url=None)
    done = {"state": "closed", "state_reason": "completed"}
    issue = edit_issue(client, repo, found["number"], done)
    return _answer(repo, paused=False, changed=True, url=issue["url"])


def read_pause(client: Client, repo: str) -> Any | None:
    """Return the open issue that pauses an app, or None when it isn't paused.

    A stranger can copy the issue into a public repo, so theirs doesn't count.

    Raises:
        HelperError: GitHub failed, so nobody knows whether the app is paused.
    """
    path = f"/repos/{repo}/issues"
    for issue in read_all(client, path, state="open", labels=LABEL):
        if is_trusted(issue) and is_pause_issue(issue):
            return issue
    return None


def paused_task(client: Client, repo: str) -> Task | None:
    """Return what to do in place of new work while an app is paused."""
    issue = read_pause(client, repo)
    if not issue:
        return None
    step = Step(
        None,
        "Paused",
        "The app is paused, so nothing new starts.",
        "Say that it's paused, and ask whether to start it again. Begin nothing new "
        "before they say so.",
        "app-status",
    )
    return Task(step, issue["html_url"])


def _answer(
    repo: str, *, paused: bool, changed: bool, url: str | None
) -> dict[str, Any]:
    """Say how the app stands now, and where a person can see it."""
    return {"repo": repo, "paused": paused, "changed": changed, "issue": url}
