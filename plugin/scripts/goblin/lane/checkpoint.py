"""Keep unfinished work on GitHub, and pick it up on another machine.

A thread's machine can go away while it waits. So each step's work is saved on a
branch of its own, where it costs no run of the checks. The branch holds one commit on
top of the real ones, with everything that was in the folder.
"""

import re
import tempfile
from pathlib import Path
from typing import Any

from goblin.github.client import Client, pick
from goblin.github.repo import look_at_repo
from goblin.lane.clone import (
    REMOTE,
    find_branch,
    find_ref,
    git,
    refuse_loose_changes,
    refuse_other_repo,
    refuse_secrets,
)
from goblin.lane.outgoing import refuse_workflows
from goblin.lane.rules import RefusedError, branch_of
from goblin.safety.secrets import GitError, run_git

LANE = re.compile(r"lane/([1-9][0-9]*)")
SAVED = "-saved"
# GitHub starts no check for a push with this in its newest message.
MESSAGE = "Saved work on #{} [skip ci]"
# A new machine may not know the person's name yet. A push drops this commit again, so
# it needs none.
WHO = {
    f"GIT_{role}_{part}": value
    for role in ("AUTHOR", "COMMITTER")
    for part, value in (("NAME", "App Goblin"), ("EMAIL", "goblin@example.invalid"))
}
NOT_A_LANE = "{} isn't the branch of an issue. Those are named like lane/12."
UNKNOWN = (
    "GitHub holds saved work for {} that this clone never picked up, maybe from "
    'another thread. Run "start" in a clone without changes to get it.'
)
ONLY_HERE = (
    "This clone has commits on {} that GitHub doesn't have. Switch to that branch and "
    'carry on there, or run "save" on it first.'
)


def find_started(client: Client, repo: str, issue: int) -> str | None:
    """Return the branch on GitHub that holds the work on an issue, or None.

    Raises:
        GitHubError: GitHub failed.
    """
    branch = branch_of(issue)
    # GitHub answers with every branch that starts like this one, so lane/20 too.
    found = client.request("GET", f"/repos/{repo}/git/matching-refs/heads/{branch}")
    names = {pick(ref, "ref")["ref"] for ref in found}
    wanted = (f"{branch}{SAVED}", branch)
    return next((name for name in wanted if f"refs/heads/{name}" in names), None)


def start(client: Client, repo: str, clone: Path, issue: int) -> dict[str, Any]:
    """Switch the clone to the branch of an issue, with all the work done on it.

    Raises:
        RefusedError: The clone holds work that this would lose.
        HelperError: GitHub failed.
    """
    newest = f"{REMOTE}/{look_at_repo(client, repo)['default_branch']}"
    refuse_other_repo(repo, clone)
    refuse_loose_changes(clone)
    git(clone, "fetch", "--quiet", "--prune", REMOTE)
    branch = branch_of(issue)
    if _count_missing(clone, f"refs/heads/{branch}", f"--remotes={REMOTE}"):
        raise RefusedError(ONLY_HERE.format(branch))
    pushed, saved = _on_github(clone, branch), _on_github(clone, f"{branch}{SAVED}")
    older = None
    # A push takes everything along. If the saved work is still there after one, the
    # thread stopped right in between.
    if saved and _count_missing(clone, pushed, saved):
        _remember(clone, branch, saved)
        older, saved = saved, ""
    git(
        clone,
        "switch",
        "--quiet",
        "-C",
        branch,
        "--no-track",
        saved or pushed or newest,
    )
    if saved:
        # Back to the last real commit. The files stay as they were saved.
        git(clone, "reset", "--quiet", "--mixed", "HEAD~1")
        _remember(clone, branch, saved)
    loose = git(clone, "status", "--porcelain").splitlines()
    return {
        "branch": branch,
        "is_new": not (saved or pushed),
        "unfinished": len(loose),
        "passed_over": older,
    }


def save(
    client: Client, repo: str, clone: Path, settled: frozenset[str] = frozenset()
) -> dict[str, Any]:
    """Put everything in the folder on GitHub, and leave the folder as it is.

    Raises:
        RefusedError: A key could get out, or GitHub holds work that isn't here.
        HelperError: GitHub failed.
    """
    main = str(look_at_repo(client, repo)["default_branch"])
    branch = find_branch(repo, clone, main)
    issue = LANE.fullmatch(branch)
    if not issue:
        raise RefusedError(NOT_A_LANE.format(branch))
    commit = _commit_all(clone, MESSAGE.format(issue[1]))
    refuse_secrets(clone, commit, settled)
    refuse_workflows(clone, main, commit)
    _replace_save(clone, branch, commit)
    _remember(clone, branch, commit)
    return {"saved": f"{branch}{SAVED}", "commit": commit}


def refuse_unknown_save(clone: Path, branch: str) -> None:
    """Stop when GitHub holds saved work that this clone never picked up.

    Raises:
        RefusedError: It does. A push would leave it behind for good.
    """
    saved = _on_github(clone, f"{branch}{SAVED}")
    if saved and saved != find_ref(clone, _known(branch)):
        raise RefusedError(UNKNOWN.format(branch))


def drop_save(clone: Path, branch: str) -> None:
    """Take the saved work away once the branch itself holds all of it."""
    if _on_github(clone, f"{branch}{SAVED}"):
        _replace_save(clone, branch, "")
        git(clone, "update-ref", "-d", _known(branch))


def clear_save(clone: Path, issue: int) -> str | None:
    """Take away what was saved for a merged issue. Return its branch if that failed."""
    branch = f"{branch_of(issue)}{SAVED}"
    try:
        git(clone, "fetch", "--quiet", "--prune", REMOTE)
        if _on_github(clone, branch):
            git(clone, "push", "--quiet", "--delete", REMOTE, f"refs/heads/{branch}")
    except RefusedError:
        return branch
    return None


def _commit_all(clone: Path, message: str) -> str:
    """Make a commit of the whole folder, and touch neither branch nor index."""
    with tempfile.TemporaryDirectory() as folder:
        index = str(Path(folder) / "index")
        git(clone, "read-tree", "HEAD", GIT_INDEX_FILE=index)
        git(clone, "add", "--all", ":/", GIT_INDEX_FILE=index)
        tree = git(clone, "write-tree", GIT_INDEX_FILE=index)
    return git(clone, "commit-tree", tree, "-p", "HEAD", "-m", message, **WHO)


def _replace_save(clone: Path, branch: str, commit: str) -> None:
    """Put another commit in place of the saved one, or nothing.

    Git refuses it when GitHub holds another one than this clone knows of.
    """
    place = f"refs/heads/{branch}{SAVED}"
    known = f"--force-with-lease={place}:{find_ref(clone, _known(branch))}"
    try:
        run_git(clone, "push", "--quiet", known, REMOTE, f"{commit}:{place}")
    except GitError as error:
        raise RefusedError(UNKNOWN.format(branch)) from error


def _remember(clone: Path, branch: str, commit: str) -> None:
    """Note which saved work this clone knows."""
    git(clone, "update-ref", _known(branch), commit)


def _known(branch: str) -> str:
    """Return where the clone keeps that note. It's never pushed."""
    return f"refs/goblin/saved/{branch}"


def _on_github(clone: Path, branch: str) -> str:
    """Return the commit of a branch on GitHub, as of the last fetch, or nothing."""
    return find_ref(clone, f"refs/remotes/{REMOTE}/{branch}")


def _count_missing(clone: Path, name: str, known: str) -> int:
    """Count the commits of a ref that aren't in another, or none without one."""
    if not name or (name.startswith("refs/") and not find_ref(clone, name)):
        return 0
    return int(git(clone, "rev-list", "--count", name, "--not", known))
