"""Send one push a round, once everything in it was checked.

A round is a push, the checks and the review. Each push starts a new one and costs a
run of the checks, so a round's fixes go out together.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from goblin.github.client import Client
from goblin.github.repo import look_at_repo
from goblin.lane.rules import RefusedError, find_builds
from goblin.lane.where import look_at_pull
from goblin.safety.pins import find_unpinned
from goblin.safety.quote import show_hidden
from goblin.safety.secrets import GitError, run_git, scan
from goblin.safety.workflow_reader import UnreadableError
from goblin.safety.workflows import FOLDER, check_workflows

REMOTE = "origin"
ELSEWHERE = "The clone pushes to another repo than {}."
NO_BRANCH = "Switch to the branch of the issue first. Nothing goes straight to {}."
UNSAVED = "Commit everything first, so that one push holds all of it. Not in a commit:"
STILL_RUNNING = (
    "GitHub is still looking at the last push. Wait until it's done, and then fix "
    "everything it found in one push."
)
IS_READY = (
    "Pull request #{} is ready to merge, and a push would start over. Merge it, and "
    "file an issue for what's left."
)
NOT_READ = "Not pushed, because it couldn't be checked: {}."
NOT_TAKEN = (
    "GitHub didn't take the push. If somebody else pushed to {}, bring their commits "
    "in first, and never push over them."
)


def push_round(
    client: Client, repo: str, clone: Path, settled: frozenset[str] = frozenset()
) -> dict[str, Any]:
    """Push the branch you're on, once the last round is over and nothing leaks.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        clone: A clone of it, on the branch of the issue.
        settled: Places that the person says hold no secret.

    Raises:
        RefusedError: The push has to wait, and why.
        HelperError: GitHub failed.
    """
    main = str(look_at_repo(client, repo)["default_branch"])
    branch = find_branch(repo, clone, main)
    if unsaved := _git(clone, "status", "--porcelain").splitlines():
        names = ", ".join(show_hidden(line[3:]) for line in unsaved)
        raise RefusedError(f"{UNSAVED} {names}.")
    unanswered = _finish_round(client, repo, branch)
    _git(clone, "fetch", "--quiet", "--prune", REMOTE)
    commit = _git(clone, "rev-parse", "HEAD").strip()
    there = _git(
        clone,
        "for-each-ref",
        "--format=%(objectname)",
        f"refs/remotes/{REMOTE}/{branch}",
    ).strip()
    if commit != there:
        _check_what_goes_out(clone, main, settled)
        try:
            run_git(clone, "push", "--quiet", REMOTE, f"{commit}:refs/heads/{branch}")
        except GitError as error:
            raise RefusedError(NOT_TAKEN.format(branch)) from error
    return {
        "pushed": commit != there,
        "branch": branch,
        "commit": commit,
        "unanswered": unanswered,
    }


def find_branch(repo: str, clone: Path, main: str) -> str:
    """Return the branch a clone is on, if it's one that may be pushed.

    Raises:
        RefusedError: It's another repo's clone, or on no branch of its own.
    """
    address = _git(clone, "remote", "get-url", "--push", REMOTE).strip()
    if not is_address_of(address, repo):
        raise RefusedError(ELSEWHERE.format(repo))
    branch = _git(clone, "branch", "--show-current").strip()
    if branch in ("", main):
        raise RefusedError(NO_BRANCH.format(main))
    return branch


def is_address_of(address: str, repo: str) -> bool:
    """Say whether an address, in any form that git takes, is this repo's."""
    parts = address.removesuffix(".git").replace(":", "/").split("/")
    return [part.lower() for part in parts[-2:]] == repo.lower().split("/")


def _finish_round(client: Client, repo: str, branch: str) -> list[int]:
    """Return the comments to answer after this push, if the last round is over."""
    builds = [pull for pull in find_builds(client, repo) if pull["branch"] == branch]
    if not builds:
        return []
    found = look_at_pull(client, repo, builds[0])
    if found["running"]:
        raise RefusedError(STILL_RUNNING)
    if found["step"] == "merge":
        raise RefusedError(IS_READY.format(found["pull_request"]))
    return list(found["unanswered"])


def _check_what_goes_out(clone: Path, main: str, settled: frozenset[str]) -> None:
    """Stop a push that holds a key, or a workflow that could give one away."""
    try:
        report = scan(clone, REMOTE, settled)
    except GitError as error:
        raise RefusedError(NOT_READ.format(error)) from error
    if not report.passed:
        raise RefusedError(report.text)
    since = f"{REMOTE}/{main}...HEAD"
    changed = _git(clone, "diff", "--name-only", "-z", since, "--", str(FOLDER))
    if changed:
        workflows = check_workflows(clone)
        problems = [workflows.text] if workflows.problems or workflows.unread else []
        problems += _find_loose_actions(clone, changed.split("\0"))
        if problems:
            raise RefusedError("\n".join(problems))


def _find_loose_actions(clone: Path, names: list[str]) -> Iterator[str]:
    """Name each outside action, in a workflow that changed, that isn't pinned."""
    for name in names:
        path = clone / name
        if not path.is_file():
            continue
        try:
            for action in find_unpinned(path.read_text(encoding="utf-8")):
                yield f"{show_hidden(name)}, line {action.line}: {action.reason}."
        except (OSError, UnicodeDecodeError, UnreadableError):
            yield f"{show_hidden(name)} couldn't be read, so it isn't checked."


def _git(clone: Path, *arguments: str) -> str:
    """Run git in the clone, and stop when it can't answer."""
    try:
        return run_git(clone, *arguments)
    except GitError as error:
        raise RefusedError(NOT_READ.format(error)) from error
