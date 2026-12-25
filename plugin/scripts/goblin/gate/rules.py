"""Check the issue, the checks and the conflicts: rules 1, 2 and 4."""

import base64
import re
from http import HTTPStatus
from typing import Any
from urllib.parse import quote as escape

from goblin.gate.parts import NO, NOT_CHECKED, YES, Answer, PullRequest, read_now
from goblin.github.checks import PASSED, read_checks
from goblin.github.client import Client, GitHubError, pick
from goblin.github.issues import read_issue
from goblin.github.pages import read_all
from goblin.github.pulls import list_threads

WORKFLOWS = ".github/workflows"
YAML_COMMENT = re.compile(r"(?:^|\s)#.*")
# What starts a workflow, up to the next name at the start of a line.
STARTS_ON = re.compile(
    r"^(['\"]?)on\1\s*:.*?(?=^[\w'\"-]+\s*:|\Z)", re.DOTALL | re.MULTILINE
)
PULL_REQUEST = re.compile(r"\bpull_request\b")

# The words GitHub closes an issue for, and the ways to name one.
CLOSES = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+(?:https://github\.com/)?"
    r"(?P<repo>[\w.-]+/[\w.-]+)?(?:#|/issues/)(?P<number>[1-9][0-9]*)\b",
    re.IGNORECASE,
)
# Comments and code, where GitHub reads the same words as plain text.
NOT_SAID = re.compile(r"<!--.*?(?:-->|\Z)|```.*?(?:```|\Z)|`[^`\n]*`", re.DOTALL)

NO_ISSUE = 'It names no issue. Write "Closes #" and the number in its description.'
ELSEWHERE = "#{} is in another repo"
CLOSED_ISSUE = "#{} is closed already"
NOT_THEIRS = "nobody who owns this repo wrote #{}"
APPROVED = "It closes {}, which an owner of this repo wrote."

NOTHING_RAN = "No check has run on this commit."
NO_WORKFLOW = "The main branch has no workflow that checks pull requests."
ALL_PASSED = "All {} passed."

NOT_OPEN = "it's {}"
DRAFT = "it's still a draft"
OTHER_BASE = "it goes into {} and not into {}"
CONFLICT = "it has a conflict with {}"
UNANSWERED = "{} on the code without an answer, the first in {}"
STILL_COUNTING = "GitHub is still looking for conflicts. Run this again in a minute."
CLEAN = "It fits on {}, and every comment on the code has an answer."


def closes_an_approved_issue(client: Client, pull: PullRequest) -> Answer:
    """Rule 1: every issue it closes was written by an owner of the repo.

    An issue that says it's approved proves nothing, and neither does a label.
    """
    named = closed_issues(client, pull)
    if not named:
        return Answer(NO, NO_ISSUE)
    problems = [
        problem
        for number, repo in sorted(named)
        if (problem := _why_not_approved(client, pull, number, repo))
    ]
    numbers = ", ".join(f"#{number}" for number, _ in sorted(named))
    return _judge(problems, APPROVED.format(numbers))


def closed_issues(client: Client, pull: PullRequest) -> set[tuple[int, str]]:
    """Return the number and the repo of each issue that merging would close."""
    found = read_now(client, pull)
    # The title becomes the commit's first line, where GitHub reads it too.
    said = NOT_SAID.sub(" ", f"{found['title']}\n{found['body']}")
    return {
        (int(issue["number"]), (issue["repo"] or pull.repo).lower())
        for issue in CLOSES.finditer(said)
    }


def every_check_passed(client: Client, pull: PullRequest) -> Answer:
    """Rule 2: every check that should run did, and passed, on this commit."""
    checks = read_checks(client, pull.repo, pull.commit)["checks"]
    if not checks:
        return Answer(NO, NOTHING_RAN)
    problems = [
        f"{check['name']} is {check['result']}"
        for check in checks
        if check["state"] != PASSED
    ]
    expected = _workflows_for_pulls(client, pull.repo)
    if not expected:
        return Answer(NO, NO_WORKFLOW)
    # A job that waits for another shows up late, so ask about whole workflows.
    runs = sorted(runs_of(client, pull), key=lambda run: int(run["id"]))
    ran = {run["path"]: run["conclusion"] or run["status"] for run in runs}
    problems += [
        f"{path} is {result}"
        for path in expected
        if (result := ran.get(path, "missing")) != "success"
    ]
    return _judge(problems, ALL_PASSED.format(_count(len(checks), "check")))


def nothing_is_in_the_way(client: Client, pull: PullRequest) -> Answer:
    """Rule 4: no conflict with the main branch, and no comment left open."""
    main = _main_branch(client, pull.repo)
    threads = list_threads(client, pull.repo, pull.number)
    found = read_now(client, pull)
    waiting = [thread["file"] for thread in threads if not thread["answered"]]
    comments = _count(len(waiting), "comment")
    checks = (
        (found["state"] != "open", NOT_OPEN.format(found["state"])),
        (found["draft"], DRAFT),
        (found["base"] != main, OTHER_BASE.format(found["base"], main)),
        (found["mergeable"] is False, CONFLICT.format(main)),
        (bool(waiting), UNANSWERED.format(comments, *waiting[:1] or [""])),
    )
    problems = [problem for is_so, problem in checks if is_so]
    if not problems and found["mergeable"] is not True:
        return Answer(NOT_CHECKED, STILL_COUNTING)
    return _judge(problems, CLEAN.format(main))


def runs_of(client: Client, pull: PullRequest) -> list[Any]:
    """Return every workflow run that this commit started as a pull request."""
    path = f"/repos/{pull.repo}/actions/runs"
    asked = {"head_sha": pull.commit, "event": "pull_request"}
    runs = read_all(client, path, inside="workflow_runs", **asked)
    # GitHub drops a filter it can't read.
    return [run for run in runs if run["head_sha"] == pull.commit]


def _judge(problems: list[str], praise: str) -> Answer:
    """Say no with every problem, or yes when there's none."""
    if not problems:
        return Answer(YES, praise)
    listed = "; ".join(problems)
    return Answer(NO, f"{listed[0].upper()}{listed[1:]}.")


def _count(number: int, thing: str) -> str:
    """Write a number of things in words a person would use."""
    return f"{number} {thing}{'' if number == 1 else 's'}"


def _main_branch(client: Client, repo: str) -> str:
    """Return the branch that everything merges into."""
    found = client.request("GET", f"/repos/{repo}")
    return str(pick(found, "default_branch")["default_branch"])


def _why_not_approved(client: Client, pull: PullRequest, number: int, repo: str) -> str:
    """Return why an issue can't carry a merge, or nothing when it can."""
    if repo != pull.repo.lower():
        return ELSEWHERE.format(number)
    issue = pick(read_issue(client, pull.repo, number), "state", "user")
    if issue["state"] != "open":
        return CLOSED_ISSUE.format(number)
    if not _is_owner(client, pull.repo, issue["user"] or {}):
        return NOT_THEIRS.format(number)
    return ""


def _is_owner(client: Client, repo: str, user: dict[str, Any]) -> bool:
    """Say whether a person has full rights here. A bot is nobody's word."""
    if user.get("type") != "User":
        return False
    path = f"/repos/{repo}/collaborators/{escape(user['login'], safe='')}/permission"
    return bool(
        pick(client.request("GET", path), "permission")["permission"] == "admin"
    )


def _workflows_for_pulls(client: Client, repo: str) -> list[str]:
    """Return the main branch's workflows that start on a pull request."""
    try:
        found = client.request("GET", f"/repos/{repo}/contents/{WORKFLOWS}")
    except GitHubError as error:
        if error.status == HTTPStatus.NOT_FOUND:
            return []
        raise
    paths = [str(pick(entry, "path")["path"]) for entry in found]
    return [
        path
        for path in paths
        if path.endswith((".yml", ".yaml")) and _is_for_pulls(client, repo, path)
    ]


def _is_for_pulls(client: Client, repo: str, path: str) -> bool:
    """Read one workflow, and say whether a pull request starts it.

    Python's own library can't read YAML, so this looks for the word. Where it
    can't tell, it says yes, and the workflow is missed instead of forgotten.
    """
    file = client.request("GET", f"/repos/{repo}/contents/{escape(path)}")
    text = base64.b64decode(pick(file, "content")["content"]).decode(errors="replace")
    text = YAML_COMMENT.sub("", text)
    start = STARTS_ON.search(text)
    return PULL_REQUEST.search(start[0] if start else text) is not None
