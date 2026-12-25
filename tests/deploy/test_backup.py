"""The database only changes after a backup of it was restored and compared."""

import os
import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import deploy
import pytest
from goblin.deploy import backup
from goblin.deploy.backup import BackupError, Server, back_up, count, read_address
from goblin.deploy.prepare import CannotPrepareError, Settings, find_gaps, render
from goblin.deploy.record import read_live

NOW = datetime(2026, 12, 25, 10, 30, tzinfo=UTC)
NAME = "goblin_backup_20261225103000"
WORD = "p@ss"
# Put together here, so that no scanner takes this made-up address for a leak.
ADDRESS = "postgresql://" + f"salon:{quote(WORD)}@db.railway.internal:5433/rail%20way"
DUMP = """\
--
-- PostgreSQL database dump
\\restrict {random}
SET client_encoding = 'UTF8';
SELECT pg_catalog.set_config('search_path', '', false);

COPY public.bookings (id, who) FROM stdin;
{bookings}\\.

COPY public."Odd (name)" ("a (b)") FROM stdin;
-- not a comment
\\.
SELECT pg_catalog.setval('public.bookings_id_seq', {next_id}, true);
\\unrestrict {random}
"""


def dump(*bookings: str, next_id: int = 2, random: str = "x1") -> str:
    """Return what pg_dump would write for a small made-up salon."""
    rows = "".join(f"{each}\n" for each in bookings)
    return DUMP.format(bookings=rows, next_id=next_id, random=random)


KEPT = dump("1\tAda", "2\tBo")
RESTORED = dump("2\tBo", "1\tAda", random="y2")


@dataclass(frozen=True)
class FakeServer(Server):
    """A server whose tools print what a test gives them."""

    kept: str = KEPT
    restored: str = RESTORED
    fails_at: str = "nothing"
    others: tuple[str, ...] = ()
    did: list[str] = field(default_factory=list)

    def lines(self, database: str, *command: str) -> Iterator[str]:
        """Note what was asked, and answer it."""
        asked = f"{command[0]} {command[-1]}"
        self.did.append(re.sub(r"/\S*/backup", "FILE", f"{database}: {asked}"))
        if self.fails_at in asked:
            raise BackupError(f"{command[0]} stopped: no room left")
        if "--data-only" in command:
            yield from (
                self.kept if command[0] == "pg_restore" else self.restored
            ).split("\n")
        elif "SELECT datname" in asked:
            yield from self.others


def server(**changes: Any) -> FakeServer:
    """Return a fake server that differs in one way."""
    return replace(FakeServer("railway", {}), **changes)


def test_a_backup_is_restored_into_an_empty_database_and_compared() -> None:
    """The order of the rows can differ, and so can a random word in the dump."""
    salon = server()

    said = back_up(salon, NOW)

    assert said == (
        f"Backup tested: {NAME}, 2 tables and 3 rows match, at 2026-12-25T10:30Z"
    )
    assert salon.did == [
        f"railway: psql --command=CREATE DATABASE {NAME} TEMPLATE template0",
        "railway: pg_dump --file=FILE",
        f"{NAME}: pg_restore FILE",
        f"{NAME}: pg_restore FILE",
        f"{NAME}: pg_dump --data-only",
    ]


@pytest.mark.parametrize(
    ("restored", "table"),
    [
        (dump("1\tAda"), "public.bookings"),
        (dump("1\tAda", "2\tBob"), "public.bookings"),
        (dump("1\tAda", "2\tBo", "2\tBo"), "public.bookings"),
        (dump("1\tAda", "2\tBo", next_id=1), "everything else"),
        (dump("1\tAda", "2\tBo").replace("public.bookings (", "b ("), "b, public.b"),
    ],
)
def test_a_copy_that_differs_is_no_backup(restored: str, table: str) -> None:
    """The same number of rows isn't enough."""
    salon = server(restored=restored)

    with pytest.raises(BackupError, match=f"differs in {re.escape(table)}"):
        back_up(salon, NOW)

    assert salon.did[-1] == f"railway: psql --command=DROP DATABASE {NAME}"


@pytest.mark.parametrize("step", ["--file=", "pg_restore", "--data-only"])
def test_a_copy_that_breaks_off_is_removed(step: str) -> None:
    """A half copy with a backup's name could be taken for one."""
    salon = server(fails_at=step)

    with pytest.raises(BackupError, match="no room left"):
        back_up(salon, NOW)

    assert salon.did[-1] == f"railway: psql --command=DROP DATABASE {NAME}"


def test_the_first_problem_is_named_even_when_the_copy_stays() -> None:
    """The second one is only about the space it takes."""
    salon = server(restored="", fails_at="DROP")

    with pytest.raises(BackupError, match=f"copy differs.*{NAME} is still there"):
        back_up(salon, NOW)


def test_a_row_that_looks_like_a_comment_counts() -> None:
    """Only lines outside a table can be left out."""
    assert count(dump().split("\n"))['public."Odd (name)"'].rows == 1


def test_keeps_the_newest_seven_backups() -> None:
    """Anything else on the server isn't this script's to remove."""
    made = [f"goblin_backup_2026010{day}000000" for day in range(1, 10)]
    salon = server(others=("railway", "goblin_backup_mine", *reversed(made)))

    assert [*backup.remove_old(salon)] == [
        f"Removed the old backup {name}" for name in made[:2]
    ]
    assert salon.did[1:] == [
        f"railway: psql --command=DROP DATABASE {name}" for name in made[:2]
    ]


def test_reads_the_address_without_showing_the_password() -> None:
    """Every tool gets it from its surroundings, where nobody sees it."""
    salon = read_address(f"{ADDRESS}?sslmode=require")

    assert salon.database == "rail way"
    assert salon.settings == {
        "PGHOST": "db.railway.internal",
        "PGPORT": "5433",
        "PGUSER": "salon",
        "PGPASSWORD": WORD,
        "PGSSLMODE": "require",
    }
    assert WORD not in repr(salon)


@pytest.fixture(name="tools")
def folder_with_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a folder that's the only place where programs are looked for."""
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder))
    return folder


def add_tool(folder: Path, name: str, script: str) -> None:
    """Add a small program."""
    path = folder / name
    path.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    path.chmod(0o755)


def test_a_tool_gets_the_database_and_no_password_in_its_command(tools: Path) -> None:
    """Anyone on the machine can read a command."""
    add_tool(tools, "psql", 'echo "$PGDATABASE $PGPASSWORD $PGHOST"; echo "$@"')

    said = read_address(ADDRESS).run("other", "psql", "--command=SELECT 1")

    assert said == "other p@ss db.railway.internal\n--command=SELECT 1"


def test_a_tool_that_fails_says_why(tools: Path) -> None:
    """The reason goes into the deploy's log."""
    add_tool(tools, "pg_dump", 'echo "wrong version" >&2; exit 1')

    with pytest.raises(BackupError, match="pg_dump stopped: wrong version"):
        read_address(ADDRESS).run("railway", "pg_dump")
    with pytest.raises(BackupError, match="pg_restore isn't installed here"):
        read_address(ADDRESS).run("railway", "pg_restore")


def test_changes_the_database_only_after_a_tested_backup(
    tools: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The exit code is the command's own, so that Railway sees a failed change."""
    changed = tmp_path / "changed"
    add_tool(tools, "alembic", f'echo "$@" > "{changed}"; exit 3')
    command = ["alembic", "upgrade", "head"]
    old = [f"goblin_backup_2026010{day}000000" for day in range(1, 9)]

    assert backup.main(command, lambda _: server(restored="")) == 1
    assert "The database wasn't changed. The restored copy" in capsys.readouterr().err
    assert not changed.exists()

    assert backup.main(command, lambda _: server(others=tuple(old))) == 3
    assert changed.read_text(encoding="utf-8") == "upgrade head\n"
    said = capsys.readouterr().out.splitlines()
    assert said[0].startswith("Backup tested: ")
    assert said[1] == f"Removed the old backup {old[0]}"


@pytest.mark.parametrize(
    ("step", "said"),
    [
        ("SELECT datname", "Couldn't look for old backups. psql stopped"),
        ("DROP", "goblin_backup_20260101000000 is still there and takes up space."),
    ],
)
def test_an_old_backup_that_stays_doesnt_stop_the_change(
    tools: Path, capsys: pytest.CaptureFixture[str], step: str, said: str
) -> None:
    """The new one was tested, and that's what counts."""
    add_tool(tools, "alembic", "exit 0")
    old = tuple(f"goblin_backup_2026010{day}000000" for day in range(1, 9))

    assert backup.main(["alembic"], lambda _: server(others=old, fails_at=step)) == 0
    assert capsys.readouterr().out.splitlines()[1].startswith(said)


@pytest.mark.parametrize(
    "address", ["", "mysql://a@b/c", "postgres:///c", "postgres://a@b", "railway"]
)
def test_an_address_it_cant_use_changes_nothing(
    address: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The address may hold a password, so it isn't repeated."""
    monkeypatch.setenv("DATABASE_URL", address)

    assert backup.main(["alembic"]) == 1
    assert "isn't the address of a Postgres database" in capsys.readouterr().err


def test_a_change_that_isnt_installed_is_named(
    tools: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The backup was fine, and the command wasn't."""
    assert not [*tools.iterdir()]
    assert backup.main(["alembic"], lambda _: server()) == 1
    assert "alembic isn't installed here." in capsys.readouterr().err


def test_a_missing_command_is_a_wrong_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without one, there's nothing to protect."""
    monkeypatch.setattr("sys.argv", ["change_database.py"])

    assert backup.main() == 2


# What the app gets.
CHANGING = Settings(
    "Sample salon",
    "example/sample-salon",
    "salon.server:app",
    change="alembic -c salon/alembic.ini upgrade head",
)


def test_an_app_with_a_database_gets_the_script_and_the_tools() -> None:
    """Railway runs it before a new version goes live."""
    files = render(CHANGING)

    assert files["scripts/change_database.py"] == Path(backup.__file__).read_text(
        encoding="utf-8"
    )
    assert "COPY scripts/change_database.py ./scripts/" in files["Dockerfile"]
    assert "cp psql pg_dump pg_restore /tools/bin" in files["Dockerfile"]
    railway = files[".railway/railway.ts"]
    assert (
        '      "python scripts/change_database.py alembic -c salon/alembic.ini '
        'upgrade head",\n'
    ) in railway
    assert "resources: [web, database]," in railway


def test_an_app_without_one_gets_none_of_it() -> None:
    """The container stays small, and no line of the other kind is left."""
    settings = Settings(CHANGING.app_name, CHANGING.repo, CHANGING.server)

    for files in (render(settings), render(CHANGING)):
        assert not [name for name, text in files.items() if "//db" in text]
        assert "#db" not in files["Dockerfile"]
    files = render(settings)
    assert "scripts/change_database.py" not in files
    assert "postgres" not in files["Dockerfile"] + files[".railway/railway.ts"]


def test_the_setting_is_laid_out_the_way_prettier_wants() -> None:
    """The app's own checks would refuse it otherwise."""
    for length, start in ((28, ' "'), (29, '\n      "')):
        change = "a" * length
        settings = Settings("Salon", "example/salon", "salon.server:app", change=change)

        value = f'{start}python scripts/change_database.py {change}",\n'
        assert f"    preDeploy:{value}" in render(settings)[".railway/railway.ts"]


def test_an_app_never_loses_its_guard_by_mistake(app: Path) -> None:
    """Leaving the option out would take the backup away."""
    (app / "scripts").mkdir()
    (app / "scripts/change_database.py").write_text("", encoding="utf-8")

    (gap,) = find_gaps(app, Settings("Salon", "example/salon", "salon.server:app"))

    assert "Say what changes its database" in gap


def test_a_command_that_could_break_out_is_refused() -> None:
    """It ends up inside code."""
    with pytest.raises(CannotPrepareError, match="one plain command"):
        Settings("Salon", "example/salon", "salon.server:app", change='a"; b')


def test_the_proof_is_kept_from_the_log(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The launch asks for it. The newest line counts."""
    (tmp_path / "docs/goblin").mkdir(parents=True)
    log = tmp_path / "log.txt"
    log.write_text("Starting\n", encoding="utf-8")
    command = ["backup", str(tmp_path), "--log", str(log)]

    assert deploy.main(command) == 1
    assert "No backup was tested in that log." in capsys.readouterr().err

    older = back_up(server(), datetime(2026, 12, 24, tzinfo=UTC))
    log.write_text(
        f"{older}{os.linesep}[info] {back_up(server(), NOW)}\n", encoding="utf-8"
    )

    assert deploy.main(command) == 0
    assert read_live(tmp_path)["backup"] == {
        "name": NAME,
        "tables": "2",
        "rows": "3",
        "at": "2026-12-25T10:30Z",
    }
    assert "restored whole: 2 tables and 3 rows." in capsys.readouterr().out
