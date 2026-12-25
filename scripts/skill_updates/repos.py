"""Read which of the owner's repos want skill updates, and for which skills.

repos.json holds the list, with one entry for each repo:

    [{"repo": "owner/name", "skills": ["stay-green", "testing"]}]

Only repos of the person who owns the skills' source can be on it. Everyone else
updates the plugin. The list is as public as this repo, so a private repo stays off
it, or its name would be out.
"""

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from goblin.github.client import HelperError
from goblin.github.repo import NAME
from sync_skills import Lock

REPOS = Path(__file__).with_name("repos.json")
SHAPE = 'Each entry needs a "repo", and "skills" with at least one name.'


class ListError(HelperError):
    """The list can't be used. The message says which entry is wrong, and why."""


@dataclass(frozen=True)
class Listed:
    """A repo that wants updates, and the skills it wants them for."""

    repo: str
    skills: tuple[str, ...]


def read_repos(lock: Lock, path: Path = REPOS) -> list[Listed]:
    """Return every listed repo, or refuse the whole list for one bad entry."""
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ListError(f"Can't read {path.name}: {error}") from error
    if not isinstance(entries, list):
        raise ListError(f"{path.name} needs to be a list. {SHAPE}")
    listed = [read_entry(entry) for entry in entries]
    if twice := find_repeated(each.repo.lower() for each in listed):
        raise ListError(f"{twice} is on the list twice.")
    for each in listed:
        check_owner(each.repo, lock)
        check_skills(each, lock)
    return listed


def read_entry(entry: Any) -> Listed:
    """Return one entry, if it has the right parts and nothing else."""
    if not isinstance(entry, dict) or entry.keys() != {"repo", "skills"}:
        raise ListError(f"{entry!r} can't be read. {SHAPE}")
    repo, skills = entry["repo"], entry["skills"]
    if not (isinstance(repo, str) and NAME.fullmatch(repo)):
        raise ListError(f"{repo!r} isn't a repo. Write it as owner/name.")
    if not (isinstance(skills, list) and skills):
        raise ListError(f"{repo} can't be read. {SHAPE}")
    if not all(isinstance(name, str) for name in skills):
        raise ListError(f"{repo} can't be read. {SHAPE}")
    return Listed(repo, tuple(skills))


def check_owner(repo: str, lock: Lock) -> None:
    """Refuse a repo that belongs to someone else."""
    owner = urlsplit(lock.source).path.split("/")[1]
    if repo.partition("/")[0].lower() != owner.lower():
        raise ListError(
            f"{repo} isn't one of {owner}'s repos. "
            "Other people get new skills by updating the plugin."
        )


def check_skills(listed: Listed, lock: Lock) -> None:
    """Refuse a skill that the source doesn't have, and one that's named twice."""
    if unknown := sorted({*listed.skills} - {*lock.skills, *lock.left_out}):
        raise ListError(f"{listed.repo} asks for {unknown[0]!r}, which isn't a skill.")
    if twice := find_repeated(listed.skills):
        raise ListError(f"{listed.repo} asks for {twice} twice.")


def find_repeated(names: Iterable[str]) -> str | None:
    """Return the first name that comes up again, or None."""
    seen: set[str] = set()
    for name in names:
        if name in seen:
            return name
        seen.add(name)
    return None
