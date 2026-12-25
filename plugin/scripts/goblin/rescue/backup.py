"""Back an app up into one file, and prove it by restoring it somewhere empty.

Nothing in the app may change until `prove` has passed. It restores everything and
compares it each time it's asked, so there's no note that could be out of date.
"""

import json
import os
import re
import shutil
import zipfile
import zlib
from collections.abc import Iterable, Iterator
from contextlib import suppress
from dataclasses import asdict, dataclass
from hashlib import file_digest
from itertools import chain
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile, TemporaryDirectory

from goblin.rescue.backup_report import (
    APP,
    DATA,
    FILE,
    FOLDER,
    LINK,
    PROGRAM,
    Contents,
    Counted,
    Held,
    Report,
    read_contents,
    write_report,
)
from goblin.rescue.files import Place, read_app
from goblin.rescue.parts import IN_A_FILE, draw_map
from goblin.rescue.tables import UnreadableTableError, count_rows, is_sqlite

CONTENTS = "backup.json"
# Git keeps a big file somewhere else, and leaves a note like this in its place.
ELSEWHERE = b"version https://git-lfs.github.com/spec/"

DAMAGE = (
    zipfile.BadZipFile,
    zlib.error,
    EOFError,
    KeyError,
    TypeError,
    ValueError,
)
# An export is often called something else, so its table can be put in front.
NAMED = re.compile(r"(\w[\w .-]*)=(.+)")

NOTHING = "There's nothing to back up. Name the app or its data."
INSIDE = "Keep the backup outside the app's folder."
UNWRITABLE = "A file's name in it can't be written down."
NO_HISTORY = "The history is in another folder. Clone the repo first."
SHORT_HISTORY = (
    "This copy holds only the newest part of the history. "
    "Get the rest first, with git fetch --unshallow."
)


class BackupError(Exception):
    """There's no backup to lean on. The message says why."""


@dataclass(frozen=True)
class Wanted:
    """What to back up, and what the person said about its tables."""

    app: Path | None
    # Each file of information, by its name in the backup.
    data: tuple[tuple[str, Path], ...] = ()
    # Tables that the builder shows and the code doesn't name.
    tables: tuple[str, ...] = ()
    # Tables that the person says hold nothing worth keeping.
    without: tuple[str, ...] = ()


def name_file(text: str) -> tuple[str, Path]:
    """Read a file's place, with its table in front or not, like members=export.csv."""
    match = NAMED.fullmatch(text)
    # A file can have that sign in its own name.
    if match and not Path(text).exists():
        table, path = match[1], Path(match[2])
        return f"{table}{path.suffix}", path
    return Path(text).name, Path(text)


def make(wanted: Wanted, target: Path) -> Report:
    """Write the backup into a new file. Only a whole one is ever left there.

    Raises:
        BackupError: Something would be missing from it, or it can't be kept there.
        OSError: A file can't be read or written.
    """
    _refuse_target(wanted, target)
    data = _by_name(wanted.data)
    held: Held = {}
    if wanted.app:
        _refuse_gaps(wanted.app)
        held = {APP: [FOLDER, ""]} | _look(wanted.app, APP)
    if data:
        held[DATA] = [FOLDER, ""]
        held |= {f"{DATA}/{name}": _describe(path) for name, path in data.items()}
    rows = _count_all(wanted.app, held, data)
    missing = _find_missing(wanted, rows)
    contents = Contents(held, rows, missing, sorted(wanted.without))
    target.parent.mkdir(parents=True, exist_ok=True)
    # Only this account can read the new file, because it can hold keys.
    with NamedTemporaryFile(dir=target.parent, delete=False) as file:
        unfinished = Path(file.name)
    try:
        _write(unfinished, contents, wanted.app, data)
        unfinished.replace(target)
    except UnicodeEncodeError as error:
        raise BackupError(UNWRITABLE) from error
    finally:
        unfinished.unlink(missing_ok=True)
    return write_report(contents, "Kept")


def prove(backup: Path) -> Report:
    """Restore a backup into an empty folder, and compare all of it.

    Raises:
        BackupError: The file isn't a backup, or it's damaged.
        OSError: It can't be read.
    """
    with TemporaryDirectory() as folder:
        empty = Path(folder)
        contents = restore(backup, empty)
        problems = list(_compare(empty, contents))
    if problems:
        return Report(False, "\n".join(["Not proved, so change nothing.", *problems]))
    return write_report(contents, "Restored into an empty folder, and it matches")


def restore(backup: Path, empty: Path) -> Contents:
    """Put everything from a backup into an empty folder, and return its contents.

    Raises:
        BackupError: The file isn't a backup, it's damaged, or the folder isn't empty.
        OSError: A file can't be read or written.
    """
    if any(empty.iterdir()):
        raise BackupError(f"{empty} isn't empty. Restore into a new folder.")
    try:
        with zipfile.ZipFile(backup) as packed:
            contents = read_contents(packed.read(CONTENTS))
            for path, (kind, holds) in contents.held.items():
                _put_back(packed, empty, path, kind, holds)
    except DAMAGE as error:
        raise BackupError(
            f"{Place(backup.name)} is damaged, or App Goblin didn't make it."
        ) from error
    return contents


def _compare(restored: Path, contents: Contents) -> Iterator[str]:
    """Name everything that came back in another way than it was kept."""
    held = _look(restored, "")
    for path in sorted({*held} | {*contents.held}):
        if held.get(path) != contents.held.get(path):
            yield f"- {Place(path)} didn't come back as it was"
    for path, rows in contents.rows.items():
        if rows is not None and path in held and count_rows(restored / path) != rows:
            yield f"- {Place(path)} has other rows than before"


def _refuse_target(wanted: Wanted, target: Path) -> None:
    """Refuse a place that would change the app or replace an older backup."""
    if not wanted.app and not wanted.data:
        raise BackupError(NOTHING)
    if wanted.app and target.resolve().is_relative_to(wanted.app.resolve()):
        raise BackupError(INSIDE)
    if target.exists():
        raise BackupError(f"{Place(target.name)} is there already. Pick a new name.")


def _refuse_gaps(app: Path) -> None:
    """Refuse a copy of the app that has left part of itself behind."""
    history = app / ".git"
    if history.is_file():
        raise BackupError(NO_HISTORY)
    if (history / "shallow").exists():
        raise BackupError(SHORT_HISTORY)


def _by_name(files: Iterable[tuple[str, Path]]) -> dict[str, Path]:
    """Return each file of information by its name, which has to be its own."""
    found: dict[str, Path] = {}
    for name, path in files:
        if name in found:
            raise BackupError(f"Two files are called {Place(name)}.")
        found[name] = path
    return found


def _look(folder: Path, under: str) -> Held:
    """Describe everything in a folder, empty folders and git's files included."""

    def fail(error: OSError) -> None:
        raise error

    held: Held = {}
    for root, folders, files in os.walk(folder, onerror=fail):
        for name in sorted((*folders, *files)):
            path = Path(root, name)
            inside = path.relative_to(folder).as_posix()
            held[str(PurePosixPath(under, inside))] = _describe(path)
    return held


def _describe(path: Path) -> list[str]:
    """Return a path's kind, and what it takes to know it again."""
    if path.is_symlink():
        return [LINK, str(path.readlink())]
    if path.is_dir():
        return [FOLDER, ""]
    if not path.is_file():
        raise BackupError(f"{Place(path.name)} isn't an ordinary file.")
    with path.open("rb") as file:
        if file.read(len(ELSEWHERE)) == ELSEWHERE:
            raise BackupError(
                f"{Place(path.name)} is only a note of where a big file is. "
                "Get the file first, with git lfs pull."
            )
        file.seek(0)
        kind = PROGRAM if os.access(path, os.X_OK) else FILE
        return [kind, file_digest(file, "sha256").hexdigest()]


def _count_all(app: Path | None, held: Held, data: dict[str, Path]) -> Counted:
    """Count the rows in each file of information, the app's own databases too."""
    rows: Counted = {}
    for name, (kind, _) in held.items():
        if app and name.startswith(f"{APP}/") and kind in {FILE, PROGRAM}:
            path = app / PurePosixPath(name).relative_to(APP)
            if is_sqlite(path):
                # A damaged one is the app's own trouble. It's kept as it is.
                with suppress(UnreadableTableError):
                    rows[name] = None
                    rows[name] = count_rows(path)
    return rows | {
        f"{DATA}/{name}": count_rows(path, Path(name).stem)
        for name, path in data.items()
    }


def _find_missing(wanted: Wanted, rows: Counted) -> list[str]:
    """Name each table that the app has and the backup doesn't.

    Raises:
        BackupError: The person left out a table that nothing knows.
    """
    needed, counted = _compare_tables(wanted, rows)
    without = {name.lower() for name in wanted.without}
    if unknown := without - counted - {name.lower() for name in needed}:
        raise BackupError(
            f"Nothing here is called {Place(min(unknown))}, so it can't be left out. "
            "Check the name."
        )
    return sorted(name for name in needed if name.lower() not in counted | without)


def _compare_tables(wanted: Wanted, rows: Counted) -> tuple[set[str], set[str]]:
    """Return the tables that the app has, and in small letters those in the backup."""
    named, hosted = _read_tables(wanted.app) if wanted.app else (set(), set())
    needed = named | {*wanted.tables}
    # A small copy for trying things out can sit in the code. With the real one at
    # a host, only what came from there counts.
    counting = (
        tables or {}
        for name, tables in rows.items()
        if not (hosted and name.startswith(f"{APP}/"))
    )
    counted = {table.lower() for table in chain.from_iterable(counting)}
    # A database with no known table is missing itself.
    return needed if needed or counted else hosted, counted


def _read_tables(app: Path) -> tuple[set[str], set[str]]:
    """Return the tables that the code names, and the databases kept at a host."""
    found = draw_map(read_app(app))
    hosted = {name for name in found.databases if not name.startswith(IN_A_FILE)}
    return {*found.tables}, hosted


def _write(
    file: Path, contents: Contents, app: Path | None, data: dict[str, Path]
) -> None:
    """Pack the contents, and every file that they name."""
    # Zip files can't hold a date before 1980. This moves such a date up to it.
    with zipfile.ZipFile(
        file, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False
    ) as packed:
        packed.writestr(CONTENTS, json.dumps(asdict(contents), indent=2))
        for name, (kind, _) in contents.held.items():
            if kind in {FILE, PROGRAM}:
                top, _, inside = name.partition("/")
                source = data[inside] if top == DATA else Path(app or "", inside)
                packed.write(source, name)


def _put_back(
    packed: zipfile.ZipFile, empty: Path, name: str, kind: str, holds: str
) -> None:
    """Restore one path, and never outside the folder."""
    path = empty / name
    if ".." in path.parts or not path.parent.resolve().is_relative_to(empty.resolve()):
        raise ValueError(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == FOLDER:
        path.mkdir(exist_ok=True)
    elif kind == LINK:
        path.symlink_to(holds)
    else:
        with packed.open(name) as entry, path.open("xb") as file:
            shutil.copyfileobj(entry, file)
        if kind == PROGRAM:
            path.chmod(0o755)
