"""Look at the clone that the lane works in, and stop when something's off."""

import re
from pathlib import Path

from goblin.lane.rules import RefusedError
from goblin.safety.quote import show_hidden
from goblin.safety.secrets import GitError, run_git, scan

REMOTE = "origin"
# The server in an address like https://host/o/r or git@host:o/r. A folder has none.
HOST = re.compile(r"\w+://(?:[^@/]*@)?([^/:]+)|(?:[^@/:]*@)?([^/:]+):(?!//)")
# Some machines reach GitHub through a program of their own.
GITHUB = {"github.com", "ssh.github.com", "localhost", "127.0.0.1"}
ELSEWHERE = "The clone reads from or pushes to another repo than {}."
NO_BRANCH = "Switch to the branch of the issue first. Nothing goes straight to {}."
LOOSE = "Commit everything first. Not in a commit:"
NOT_READ = "Nothing went out, because it couldn't be checked: {}."


def git(clone: Path, *arguments: str, **settings: str) -> str:
    """Run git in the clone, and return what it prints without the last line break.

    Raises:
        RefusedError: Git can't answer.
    """
    try:
        return run_git(clone, *arguments, **settings).removesuffix("\n")
    except GitError as error:
        raise RefusedError(NOT_READ.format(error)) from error


def find_ref(clone: Path, name: str) -> str:
    """Return the commit that a branch or another ref points to, or nothing."""
    found = git(clone, "for-each-ref", "--format=%(refname) %(objectname)", name)
    # A name also matches everything in a folder of that name.
    for line in found.splitlines():
        ref, _, commit = line.partition(" ")
        if ref == name:
            return commit
    return ""


def refuse_other_repo(repo: str, clone: Path) -> None:
    """Stop when the clone belongs to another repo.

    Raises:
        RefusedError: It does, or git can't tell.
    """
    # Git can read from one address and push to others.
    read = git(clone, "remote", "get-url", "--all", REMOTE)
    pushed = git(clone, "remote", "get-url", "--all", "--push", REMOTE)
    for address in (*read.splitlines(), *pushed.splitlines()):
        if not _leads_to(repo, address):
            raise RefusedError(ELSEWHERE.format(repo))


def _leads_to(repo: str, address: str) -> bool:
    """Say whether an address is the repo's on GitHub, or a folder of that name."""
    if not re.search(rf"[/:]{re.escape(repo)}(?:\.git)?/?$", address, re.IGNORECASE):
        return False
    host = HOST.match(address)
    return not host or (host[1] or host[2]).lower() in GITHUB


def find_branch(repo: str, clone: Path, main: str) -> str:
    """Return the branch a clone is on, if it's one that may be pushed.

    Raises:
        RefusedError: It's another repo's clone, or on no branch of its own.
    """
    refuse_other_repo(repo, clone)
    branch = git(clone, "branch", "--show-current")
    if branch in ("", main):
        raise RefusedError(NO_BRANCH.format(main))
    return branch


def refuse_loose_changes(clone: Path) -> None:
    """Stop when something isn't in a commit, and name it.

    Raises:
        RefusedError: A file was changed, added or taken away since.
    """
    if loose := git(clone, "status", "--porcelain").splitlines():
        names = ", ".join(show_hidden(line[3:]) for line in loose)
        raise RefusedError(f"{LOOSE} {names}.")


def refuse_secrets(clone: Path, newest: str, settled: frozenset[str]) -> None:
    """Stop when a commit that's about to go out holds a key.

    Raises:
        RefusedError: One does, or nobody could look.
    """
    try:
        report = scan(clone, REMOTE, settled, newest)
    except GitError as error:
        raise RefusedError(NOT_READ.format(error)) from error
    if not report.passed:
        raise RefusedError(report.text)
