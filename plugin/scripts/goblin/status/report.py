"""Say in one line how an app is doing.

A line holds names, numbers and the goblin's own words. Titles stay out of it,
because they're words from outside.
"""

from collections.abc import Iterable
from dataclasses import replace
from http import HTTPStatus
from typing import Any

from goblin.github.checks import FAILED, NONE, PASSED, PENDING, read_checks
from goblin.github.client import Client, GitHubError, HelperError
from goblin.github.issues import is_trusted
from goblin.github.pages import read_all
from goblin.github.repo import OutOfReachError
from goblin.state.github_state import read_work, sum_up, sum_up_clean_up
from goblin.state.look import look_in_repo
from goblin.state.resume import LISTED
from goblin.state.steps import name_the_step
from goblin.status.pause import read_pause

# The person's part in each step. The goblin does the other steps by itself.
THEIR_PART = {
    "Rescue": "a yes before anything in it changes",
    "Idea": "what you want to build",
    "Interview": "your answers",
    "Decide": "your picks on the decision sheet",
    "Scope": "your stops on the scope slider",
    "Repo": "a yes to set up its repo",
    "Epic": "a yes to the list of issues",
    "Look": "your picks for the design",
    "Launch": "a try on your phone, then a yes",
}
# The label on an issue that was put aside after too many failed tries.
STUCK = "blocked"
MAIN = {
    PASSED: "The main branch passes its checks.",
    FAILED: "The main branch fails its checks.",
    PENDING: "The main branch's checks are still running.",
    NONE: "No check has run on the main branch.",
}
# GitHub's two ways to say that a branch has no commit yet.
NO_COMMIT = (HTTPStatus.CONFLICT, HTTPStatus.UNPROCESSABLE_ENTITY)


def report(client: Client, repos: Iterable[str]) -> dict[str, Any]:
    """Describe each app, with the ones that need the person first.

    An app that can't be read gets a place of its own, because calling it quiet
    could hide the one that needs help.
    """
    apps, unreadable = [], []
    for repo in repos:
        try:
            apps.append(read_app(client, repo))
        except HelperError as error:
            unreadable.append(_unread(repo, error))
    apps.sort(key=_urgency)
    summary = _sum_up(len(apps), [app["repo"] for app in unreadable])
    return {"summary": summary, "apps": apps, "unreadable": unreadable}


def _urgency(app: dict[str, Any]) -> tuple[bool, ...]:
    """Put a red main branch first, then stuck work, then the other questions."""
    is_asking = bool(app["waits_on_you"])
    return app["main"] != FAILED, not (is_asking and app["stuck"]), not is_asking


def _sum_up(read: int, unreadable: list[str]) -> str:
    """Say how many apps were read, and name the others."""
    if not read and not unreadable:
        return "There's no app on the list yet."
    was_read = f"{read or 'No'} app{'s' if read > 1 else ''} read"
    if not unreadable:
        return f"{was_read}."
    return f"{was_read}, {len(unreadable)} not: {', '.join(unreadable)}."


def _unread(repo: str, error: HelperError) -> dict[str, str]:
    """Say that nobody knows how an app is doing, and why."""
    reason = (
        "It doesn't exist, or this session has no access to it."
        if isinstance(error, OutOfReachError)
        else "GitHub didn't give a full answer."
    )
    line = f"{repo}: couldn't be read, so its state is unknown. {reason}"
    return {"repo": repo, "why": str(error), "line": line}


def read_app(client: Client, repo: str) -> dict[str, Any]:
    """Return an app's step, what's open, what's broken and what waits.

    Raises:
        OutOfReachError: There is no such repo, or no access to it.
        HelperError: GitHub failed, or part of a list is missing.
    """
    found = look_in_repo(client, repo)
    work = read_work(client, repo)
    issues = [each for each in work if each["state"] == "open" and not _is_epic(each)]
    pulls = read_all(client, f"/repos/{repo}/pulls", state="open")
    far = replace(found, issues=sum_up(work), clean_up=sum_up_clean_up(work))
    step = name_the_step(far)
    paused = read_pause(client, repo) is not None
    stuck = [issue["number"] for issue in issues if _is_stuck(issue)]
    app = {
        "repo": repo,
        "number": step.number,
        "step": step.step,
        "paused": paused,
        "open": {"issues": len(issues), "pulls": len([*filter(is_trusted, pulls)])},
        "stuck": stuck,
        "main": _main_branch(client, repo),
        "waits_on_you": [] if paused else _waits(step.step, stuck),
    }
    return app | {"line": " ".join(tell(app))}


def _is_epic(issue: Any) -> bool:
    """Say whether an issue only groups others, which are counted by themselves."""
    children = (issue.get("sub_issues_summary") or {}).get("total")
    return bool(children or LISTED.search(issue.get("body") or ""))


def _waits(step: str, stuck: list[int]) -> list[str]:
    """Name what can't go on without the person."""
    waits = [THEIR_PART[step]] if step in THEIR_PART else []
    if stuck:
        kind = "issue" if len(stuck) == 1 else "issues"
        numbers = ", ".join(f"#{number}" for number in stuck)
        waits.append(f"{kind} {numbers}, put aside until you decide")
    return waits


def _is_stuck(issue: Any) -> bool:
    """Say whether an issue carries the label for that."""
    return STUCK in {label["name"].lower() for label in issue["labels"]}


def _main_branch(client: Client, repo: str) -> str:
    """Return the state of the newest commit on the main branch."""
    try:
        return str(read_checks(client, repo, "HEAD")["state"])
    except GitHubError as error:
        if error.status in NO_COMMIT:
            return NONE
        raise


def tell(app: dict[str, Any]) -> tuple[str, ...]:
    """Return the parts of an app's line: its name, its step, and three facts."""
    counts = [
        f"{count} {kind}{'' if count == 1 else 's'}"
        for kind, count in zip(
            ("issue", "pull request"), app["open"].values(), strict=True
        )
        if count
    ]
    waits = "; ".join(app["waits_on_you"])
    step = f"{app['step']}, paused" if app["paused"] else app["step"]
    return (
        f"{app['repo']}:",
        f"{step}.",
        f"Open: {' and '.join(counts)}." if counts else "Nothing is open.",
        MAIN[app["main"]],
        f"Waits on you: {waits}." if waits else "Nothing waits on you.",
    )
