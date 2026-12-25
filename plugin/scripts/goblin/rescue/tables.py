"""Count the rows in a file of saved information, by reading every one of them."""

import csv
import json
import shutil
import sqlite3
import sys
from collections.abc import Iterable
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from goblin.rescue.files import Place

SQLITE = b"SQLite format 3\0"
# What a database writes beside its file, until it tidies up.
BESIDE = ("-wal", "-journal")

DAMAGED = "the database is damaged"
NO_HEADING = "it has no heading"
NOT_ROWS = "it isn't a list of rows"

Rows = dict[str, int]


class UnreadableTableError(Exception):
    """A file of saved information can't be read all the way through."""


def count_rows(path: Path, table: str = "") -> Rows | None:
    """Count the rows of each table in a file.

    Args:
        path: The file.
        table: The table that a file of rows holds. It's the file's name if left out.

    Returns:
        Each table with its rows, or nothing for a kind of file that can only be
        read by the database it came from.

    Raises:
        UnreadableTableError: Something in it is damaged or cut off.
        OSError: The file can't be read.
    """
    name = Place(path.name)
    try:
        if is_sqlite(path):
            return _count_sqlite(path)
        if reader := READERS.get(path.suffix.lower()):
            return {table or path.stem: reader(path)}
    except (TypeError, ValueError, csv.Error, sqlite3.Error) as error:
        raise UnreadableTableError(f"{name} can't be read: {error}") from error
    return None


def is_sqlite(path: Path) -> bool:
    """Say whether a file is a whole database of its own."""
    with path.open("rb") as file:
        return file.read(len(SQLITE)) == SQLITE


def _count_sqlite(path: Path) -> Rows:
    """Count the rows in a copy, because opening a database can write to it."""
    with TemporaryDirectory() as folder:
        copy = Path(folder) / "copy"
        shutil.copyfile(path, copy)
        for ending in BESIDE:
            beside = path.with_name(path.name + ending)
            if beside.is_file():
                shutil.copyfile(beside, copy.with_name(copy.name + ending))
        with closing(sqlite3.connect(copy)) as database:
            (state,) = database.execute("pragma integrity_check(1)").fetchone()
            if state != "ok":
                raise ValueError(DAMAGED)
            names = database.execute(
                "select name from sqlite_master where type = 'table'"
                " and name not like 'sqlite\\_%' escape '\\'"
            ).fetchall()
            return {name: _count_table(database, name) for (name,) in names}


def _count_table(database: sqlite3.Connection, name: str) -> int:
    """Count the rows of one table."""
    quoted = name.replace('"', '""')
    # A table's name can't be passed as a value. The doubled quotes keep it a name.
    query = f'select count(*) from "{quoted}"'  # nosec B608
    (count,) = database.execute(query).fetchone()
    return int(count)


def _count_csv(path: Path) -> int:
    """Count the rows under the heading, and refuse one of another width."""
    csv.field_size_limit(sys.maxsize)
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.reader(file, strict=True)
        heading = next(rows, None)
        if not heading:
            raise ValueError(NO_HEADING)
        count = 0
        for row in filter(None, rows):
            count += 1
            if len(row) != len(heading):
                raise ValueError(
                    f"row {count} has {len(row)} values under {len(heading)} headings"
                )
    return count


def _count_json(path: Path) -> int:
    """Count the rows in a list of them."""
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list):
        raise TypeError(NOT_ROWS)
    return _count_objects(rows)


def _count_json_lines(path: Path) -> int:
    """Count the rows in a file with one on each line."""
    with path.open(encoding="utf-8-sig") as file:
        return _count_objects(json.loads(line) for line in file if line.strip())


def _count_objects(rows: Iterable[object]) -> int:
    """Count rows, and refuse anything that isn't one."""
    count = 0
    for row in rows:
        count += 1
        if not isinstance(row, dict):
            raise TypeError(f"row {count} isn't a row of a table")
    return count


READERS = {
    ".csv": _count_csv,
    ".json": _count_json,
    ".jsonl": _count_json_lines,
    ".ndjson": _count_json_lines,
}
