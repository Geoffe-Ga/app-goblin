"""Change a Postgres database only after a backup of it was tested.

    change_database.py COMMAND ...    like: change_database.py alembic upgrade head

App Goblin puts this file in an app, and Railway runs it before each new version
goes live. It copies the database into an empty one, and compares every table by
its number of rows and a checksum. Only when both match does the command run.

The copy stays on the same server, named goblin_backup_ and the time, so going
back means using that name. It protects from a bad change, and not from losing the
server. The address comes from DATABASE_URL and is never printed.

Exit codes: 0 done, 1 the database wasn't changed, and why, or the command's own.
"""

import hashlib
import os
import re
import shutil
import subprocess  # nosec B404 - Postgres's own tools make the copy
import sys
import tempfile
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

PREFIX = "goblin_backup_"
BACKUP = re.compile(rf"{PREFIX}\d{{14}}")
KEPT = 7
TESTED = "Backup tested"
ADDRESS = "DATABASE_URL"
TOOLS = ("psql", "pg_dump", "pg_restore")

NAME = r'(?:"(?:[^"]|"")+"|[^\s".]+)'
COPY = re.compile(rf"COPY (?P<table>{NAME}(?:\.{NAME})?) \(.*\) FROM stdin;")
END_OF_TABLE = "\\."
# These differ between two copies of the same data. The first two are random.
NOISE = re.compile(r"\\restrict |\\unrestrict |--|SET |$|SELECT pg_catalog\.set_config")
OTHER = "everything else"
NO_PROOF = "No backup was tested in that log."


PROOF = re.compile(
    rf"{TESTED}: (?P<name>{BACKUP.pattern}), (?P<tables>\d+) tables and "
    r"(?P<rows>\d+) rows match, at (?P<at>[\d-]{10}T\d\d:\d\dZ)"
)


class BackupError(Exception):
    """There's no tested backup, so nothing may change. The message says why."""


@dataclass
class Table:
    """How many rows a table has, and a checksum that ignores their order."""

    rows: int = 0
    checksum: int = 0

    def add(self, row: str) -> None:
        """Count one more row."""
        self.rows += 1
        digest = hashlib.sha256(row.encode("utf-8", errors="surrogateescape"))
        self.checksum = (self.checksum + int.from_bytes(digest.digest())) % 2**256


@dataclass(frozen=True)
class Server:
    """A Postgres server, reached with its own tools. The password never shows."""

    database: str
    settings: dict[str, str] = field(repr=False)

    def run(self, database: str, *command: str) -> str:
        """Run one tool on a database, and return what it printed.

        Raises:
            BackupError: The tool isn't there, or it failed.
        """
        return "\n".join(self.lines(database, *command))

    def lines(self, database: str, *command: str) -> Iterator[str]:
        """Run one tool on a database, and return each line as it comes.

        Raises:
            BackupError: The tool isn't there, or it failed.
        """
        name, *options = command
        program = shutil.which(name)
        if program is None:
            raise BackupError(f"{name} isn't installed here.")
        with (
            tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as said,
            subprocess.Popen(  # nosec B603 - one of three fixed tools, and no shell
                [program, *options],
                env=os.environ | self.settings | {"PGDATABASE": database},
                stdout=subprocess.PIPE,
                stderr=said,
                encoding="utf-8",
                errors="surrogateescape",
            ) as running,
        ):
            for line in running.stdout or ():
                yield line.removesuffix("\n")
            if running.wait():
                said.seek(0)
                raise BackupError(f"{name} stopped: {said.read().strip()}")


def read_address(address: str) -> Server:
    """Split the address, so that no tool gets the password on its command line.

    Raises:
        BackupError: It isn't the address of a Postgres database.
    """
    parts = urlsplit(address)
    database = unquote(parts.path.lstrip("/"))
    if not (parts.scheme in {"postgres", "postgresql"} and parts.hostname and database):
        raise BackupError(f"{ADDRESS} isn't the address of a Postgres database.")
    settings = {
        "PGHOST": parts.hostname,
        "PGPORT": str(parts.port or 5432),
        "PGUSER": unquote(parts.username or "postgres"),
        "PGPASSWORD": unquote(parts.password or ""),
    }
    if mode := parse_qs(parts.query).get("sslmode"):
        settings["PGSSLMODE"] = mode[0]
    return Server(database, settings)


def count(lines: Iterable[str]) -> dict[str, Table]:
    """Return the rows and the checksum of each table in a dump of the data."""
    tables: dict[str, Table] = defaultdict(Table)
    inside = None
    for line in lines:
        if inside is None:
            if opening := COPY.fullmatch(line):
                inside = tables[opening["table"]]
            elif not NOISE.match(line):
                tables[OTHER].add(line)
        elif line == END_OF_TABLE:
            inside = None
        else:
            inside.add(line)
    return tables.copy()


def compare(kept: dict[str, Table], restored: dict[str, Table]) -> None:
    """Make sure that a restored copy holds what the backup holds.

    Raises:
        BackupError: A table differs.
    """
    different = [
        name for name in sorted(kept | restored) if kept.get(name) != restored.get(name)
    ]
    if different:
        raise BackupError(f"The restored copy differs in {', '.join(different)}.")


def back_up(server: Server, now: datetime) -> str:
    """Copy the database into an empty one, and prove that nothing is missing.

    Returns:
        One line that says what was tested, and when.

    Raises:
        BackupError: The copy failed or differs. It's removed again.
    """
    name = f"{PREFIX}{now:%Y%m%d%H%M%S}"
    # The copy starts from nothing, so it can only hold what the backup holds.
    empty = f"CREATE DATABASE {name} TEMPLATE template0"
    server.run(server.database, "psql", *_sql(empty))
    try:
        with tempfile.TemporaryDirectory() as folder:
            file = str(Path(folder) / "backup")
            server.run(server.database, "pg_dump", "--format=custom", f"--file={file}")
            restore = ("--no-owner", "--no-acl", "--exit-on-error", f"--dbname={name}")
            server.run(name, "pg_restore", *restore, file)
            kept = count(
                server.lines(name, "pg_restore", "--data-only", "--file=-", file)
            )
        restored = count(server.lines(name, "pg_dump", "--data-only"))
        compare(kept, restored)
    except BackupError as error:
        # The first reason is the one that matters, even when this fails as well.
        if problem := _remove(server, name):
            raise BackupError(f"{error} {problem}") from error
        raise
    tables = {table: held for table, held in kept.items() if table != OTHER}
    rows = sum(held.rows for held in tables.values())
    return (
        f"{TESTED}: {name}, {len(tables)} tables and {rows} rows match, "
        f"at {now:%Y-%m-%dT%H:%M}Z"
    )


def read_proof(log: str) -> dict[str, str]:
    """Find the newest tested backup in the log of a deploy.

    Raises:
        BackupError: The log has none.
    """
    found = [*PROOF.finditer(log)]
    if not found:
        raise BackupError(NO_PROOF)
    return found[-1].groupdict()


def remove_old(server: Server) -> Iterator[str]:
    """Remove all but the newest backups, and say how that went.

    The new backup is fine either way, so a problem here stops nothing.
    """
    listing = _sql("SELECT datname FROM pg_database")
    try:
        listed = server.run(server.database, "psql", *listing).split()
    except BackupError as error:
        yield f"Couldn't look for old backups. {error}"
        return
    for name in sorted(filter(BACKUP.fullmatch, listed))[:-KEPT]:
        yield _remove(server, name) or f"Removed the old backup {name}"


def _remove(server: Server, name: str) -> str:
    """Remove one backup, and return what went wrong, if anything did."""
    try:
        server.run(server.database, "psql", *_sql(f"DROP DATABASE {name}"))
    except BackupError as error:
        return f"{name} is still there and takes up space. {error}"
    return ""


def _sql(statement: str) -> tuple[str, ...]:
    """Return what psql needs to run one statement and print only its answer."""
    return (
        "--no-psqlrc",
        "--tuples-only",
        "--no-align",
        "--set=ON_ERROR_STOP=1",
        f"--command={statement}",
    )


def run_change(command: list[str]) -> int:
    """Run the command that changes the database, and return its exit code."""
    program = shutil.which(command[0])
    if program is None:
        raise BackupError(f"{command[0]} isn't installed here.")
    return subprocess.run(  # nosec B603 - the app's own command, and no shell
        [program, *command[1:]], check=False
    ).returncode


def main(
    argv: list[str] | None = None,
    connect: Callable[[str], Server] = read_address,
) -> int:
    """Back up, test the backup, and only then change the database."""
    command = sys.argv[1:] if argv is None else argv
    if not command:
        print("Name the command that changes the database.", file=sys.stderr)
        return 2
    try:
        server = connect(os.environ.get(ADDRESS, ""))
        print(back_up(server, datetime.now(UTC)), flush=True)
        for line in remove_old(server):
            print(line, flush=True)
        code = run_change(command)
    except BackupError as error:
        print(f"The database wasn't changed. {error}", file=sys.stderr)
        return 1
    return code


if __name__ == "__main__":
    sys.exit(main())
