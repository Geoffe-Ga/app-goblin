"""Compare a repo's copies with the newest skills at the source."""

import tempfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from skill_drift import (
    SOURCE,
    Origin,
    as_code,
    fetch_source,
    list_folders,
    read_versions,
)
from sync_skills import SCRIPT_FILE, SKILL_FILE, SOURCE_FOLDER, SyncError, run_git

from .merge import find_edited
from .target import File, Snapshot

MOST_SUBJECTS = 10


@dataclass(frozen=True)
class Source:
    """A fetched copy of the source, with every version its skills had."""

    address: str
    commit: str
    repo: Path
    folders: dict[str, str]
    versions: dict[str, dict[str, Origin]]


@dataclass(frozen=True)
class Update:
    """What it takes to bring one skill up to date in one repo.

    version is git's hash of the skill's folder at the source, which names exactly
    these files. A file that's None goes away. When the repo edited some of the
    files itself, those are named, and no file changes.
    """

    name: str
    version: str
    files: dict[str, File | None]
    notes: tuple[str, ...]
    subjects: tuple[str, ...]
    edited: tuple[str, ...]


@contextmanager
def open_source(place: str, address: str) -> Iterator[Source]:
    """Fetch the source from a place, for as long as it's needed.

    The address is where people find it, also when the place is a local clone.
    """
    with tempfile.TemporaryDirectory() as folder:
        repo = Path(folder)
        fetch_source(repo, place)
        commit = run_git(repo, "rev-parse", SOURCE).decode().strip()
        folders = list_folders(repo, SOURCE, SOURCE_FOLDER)
        yield Source(address, commit, repo, folders, read_versions(repo))


def list_files(source: Source, name: str) -> dict[str, File]:
    """Return the newest files of one skill, by path."""
    if name not in source.folders:
        raise SyncError(f"{name} is gone at the source. Take it off the list.")
    folder = f"{SOURCE_FOLDER}/{name}/"
    listing = run_git(source.repo, "ls-tree", "-r", "-z", SOURCE, "--", folder)
    files = {}
    for entry in listing.decode().split("\0")[:-1]:
        details, path = entry.split("\t", 1)
        mode, _, blob = details.split()
        if mode not in {SKILL_FILE, SCRIPT_FILE}:
            raise SyncError(f"{path} isn't a plain file, so it isn't copied.")
        files[path] = File(mode, blob)
    return files


def find_updates(source: Source, there: Snapshot, names: Iterable[str]) -> list[Update]:
    """Return an update for each of these skills that differs from its source."""
    updates = (compare_skill(source, there, name) for name in names)
    return [update for update in updates if update.notes]


def compare_skill(source: Source, there: Snapshot, name: str) -> Update:
    """Work out what one skill needs.

    A file that only this repo has stays, and so does a skill that it edited.
    """
    folder = f"{SOURCE_FOLDER}/{name}"
    newest = list_files(source, name)
    held = {
        path: file
        for path, file in there.files.items()
        if path.startswith(f"{folder}/")
    }
    files: dict[str, File | None] = {
        path: file for path, file in newest.items() if held.get(path) != file
    }
    dropped = (held.keys() - newest.keys()) & source.versions.keys()
    files |= dict.fromkeys(sorted(dropped))
    edited = find_edited(held, source.versions)
    origin = source.versions.get(folder, {}).get(there.folders.get(folder, ""))
    return Update(
        name=name,
        version=source.folders[name],
        files={} if edited else files,
        notes=tuple(
            as_code(path.removeprefix(f"{folder}/")) + note_on(path, file, held)
            for path, file in files.items()
        ),
        subjects=read_subjects(source, folder, origin) if origin else (),
        edited=edited,
    )


def note_on(path: str, file: File | None, held: dict[str, File]) -> str:
    """Say what happens to a file, unless it just changes."""
    if file is None:
        return " (removed)"
    return "" if path in held else " (new)"


def read_subjects(source: Source, folder: str, origin: Origin) -> tuple[str, ...]:
    """Return the first line of each commit since the version a repo has."""
    since = f"{origin.commit}..{SOURCE}"
    log = run_git(source.repo, "log", "-z", "--format=%s", since, "--", folder)
    subjects = [
        as_code(line) for line in log.decode(errors="replace").split("\0") if line
    ]
    more = len(subjects) - MOST_SUBJECTS
    kept = subjects[:MOST_SUBJECTS]
    return (*kept, *([f"and {more} more"] if more > 0 else []))


def read_blob(source: Source, blob: str) -> bytes:
    """Return what's in one of the source's files, by its hash."""
    return run_git(source.repo, "cat-file", "blob", blob)
