"""Say which shared skills have changed at their source since they were copied.

    PYTHONPATH=plugin/scripts python3 scripts/skill_drift.py
    PYTHONPATH=plugin/scripts python3 scripts/skill_drift.py --issue-in OWNER/REPO

The first prints what differs and changes nothing. The second also keeps one issue
in step with it, with the key in GH_TOKEN: it opens the issue, rewrites it when
something else differs, and closes it when nothing does. Someone who closes the
issue hears nothing more until the next difference.
"""

import argparse
import hashlib
import os
import sys
import tempfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.github.client import API, Client, HelperError
from goblin.github.issues import MARKER, create_issue, edit_issue, find_marked
from goblin.github.repo import repo_name
from goblin.safety.quote import show_hidden
from sync_skills import (
    ROOT,
    SOURCE_FOLDER,
    Lock,
    SyncError,
    list_skills,
    read_lock,
    read_skill,
    run_git,
)

SOURCE = "refs/heads/source"
ISSUE = "skill-drift"
TITLE = "The shared skills have changed at their source"
IN_STEP = "Every copy matches its source again."
OPENING = "App Goblin's copies are older than the skills at {}."
UPDATE = """\
To bring the copies up to date, run this and open a pull request:

```
python3 scripts/sync_skills.py --commit {}
```"""
GONE_FIRST = "Take each skill that's gone out of plugin/skills.lock.json first."
CLOSING = (
    "A weekly check keeps this issue current, and closes it when nothing differs. "
    "If you close it yourself, it stays closed until something else changes."
)


@dataclass(frozen=True)
class Drift:
    """How the source differs from the lock: skills by name, files in words."""

    changed: dict[str, list[str]]
    gone: list[str]
    new: list[str]

    def names(self) -> list[str]:
        """Return every skill that differs."""
        return [*self.changed, *self.gone, *self.new]


def fetch_source(repo: Path, source: str) -> None:
    """Bring the source's main branch, with its history, into an empty repo."""
    run_git(repo, "init", "--quiet", "--bare")
    run_git(repo, "fetch", "--quiet", "--", source, f"HEAD:{SOURCE}")


def as_code(text: str) -> str:
    """Show a name from outside as it is, so nothing in it works as Markdown."""
    return f"`{show_hidden(text).replace('`', '<backtick>')}`"


def compare_files(repo: Path, name: str, locked: dict[str, str]) -> list[str]:
    """Say in words which files of one skill differ from their fingerprints."""
    found = {
        inner: hashlib.sha256(file.content).hexdigest()
        for inner, file in read_skill(repo, SOURCE, name).items()
    }
    notes = dict.fromkeys(found.keys() - locked.keys(), " (new)")
    notes |= dict.fromkeys(locked.keys() - found.keys(), " (removed)")
    return [
        as_code(inner) + notes.get(inner, "")
        for inner in sorted(found.keys() | locked.keys())
        if found.get(inner) != locked.get(inner)
    ]


def find_drift(repo: Path, lock: Lock) -> Drift:
    """Compare the lock with the newest commit of the source."""
    there = list_skills(repo, SOURCE)
    files = {
        name: compare_files(repo, name, locked)
        for name, locked in lock.skills.items()
        if name in there
    }
    return Drift(
        changed={name: differing for name, differing in files.items() if differing},
        gone=sorted(lock.skills.keys() - there),
        new=sorted(there - lock.skills.keys() - {*lock.left_out}),
    )


def last_change(repo: Path, names: Iterable[str]) -> str:
    """Return the newest commit that touched one of these skills.

    The source's newest commit would do as well, but it moves with every change
    there, and the issue would then be rewritten for nothing.
    """
    folders = [f"{SOURCE_FOLDER}/{name}" for name in names]
    return (
        run_git(repo, "log", "-1", "--format=%H", SOURCE, "--", *folders)
        .decode()
        .strip()
    )


def describe(repo: Path, lock: Lock) -> str:
    """Write what differs, or nothing at all when every copy matches."""
    drift = find_drift(repo, lock)
    if not drift.names():
        return ""
    parts = [OPENING.format(lock.source), *list_drift(drift)]
    parts.append(UPDATE.format(last_change(repo, drift.names())))
    if drift.gone:
        parts.append(GONE_FIRST)
    return "\n\n".join([*parts, CLOSING])


def list_drift(drift: Drift) -> Iterator[str]:
    """Write one list for each way that the skills can differ."""
    changed = [f"{as_code(name)}: {', '.join(f)}" for name, f in drift.changed.items()]
    yield from list_skill_names("Changed at the source", changed)
    yield from list_skill_names("No longer at the source", map(as_code, drift.gone))
    yield from list_skill_names("New there, and not bundled", map(as_code, drift.new))


def list_skill_names(heading: str, items: Iterable[str]) -> Iterator[str]:
    """Write a list under its heading, unless it's empty."""
    if lines := [f"- {item}" for item in items]:
        yield "\n".join([f"**{heading}**", "", *lines])


def keep_issue(client: Client, repo: str, found: str) -> str:
    """Make the one issue say what was found, and return what was done to it."""
    issue = find_marked(client, repo, ISSUE)
    if issue is None:
        if not found:
            return "No issue is needed."
        content = {"title": TITLE, "body": found, "labels": []}
        made = create_issue(client, repo, content, ISSUE)
        return f"Opened issue #{made['number']}."
    return rewrite_issue(client, repo, issue, found)


def rewrite_issue(client: Client, repo: str, issue: Any, found: str) -> str:
    """Change the issue only when it says something else than what was found."""
    number, is_open = issue["number"], issue["state"] == "open"
    body = f"{MARKER.format(ISSUE)}\n{found or IN_STEP}"
    # GitHub may send back other line endings than it was given.
    is_same = (issue["body"] or "").splitlines() == body.splitlines()
    if is_same and (found or not is_open):
        return f"Issue #{number} says this already."
    if not found:
        edit_issue(client, repo, number, {"body": body, "state": "closed"})
        return f"Closed issue #{number}."
    edit_issue(client, repo, number, {"body": body, "state": "open"})
    return f"{'Rewrote' if is_open else 'Reopened'} issue #{number}."


def main(arguments: list[str] | None = None, root: Path = ROOT, api: str = API) -> int:
    """Print what differs, and keep the issue if one was asked for."""
    parser = argparse.ArgumentParser(
        description="Find shared skills that changed at their source."
    )
    parser.add_argument("--issue-in", type=repo_name, metavar="OWNER/REPO")
    options = parser.parse_args(arguments)
    key = os.environ.get("GH_TOKEN")
    if options.issue_in and not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    try:
        lock = read_lock(root / "plugin" / "skills.lock.json")
        with tempfile.TemporaryDirectory() as folder:
            fetch_source(Path(folder), lock.source)
            found = describe(Path(folder), lock)
        print(found or "Every copy matches the newest skills at the source.")
        if options.issue_in and key:
            print(keep_issue(Client(key, api), options.issue_in, found))
    except (SyncError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
