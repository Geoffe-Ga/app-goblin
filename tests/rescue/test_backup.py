"""A backup holds everything, and only a restore that matches counts as proof."""

import json
import os
import shutil
import sqlite3
import zipfile
from collections.abc import Callable
from contextlib import closing
from hashlib import sha256
from pathlib import Path

import pytest
import rescue_backup
from goblin.rescue.backup import BackupError, Wanted, make, name_file, prove, restore
from goblin.rescue.tables import UnreadableTableError, count_rows

from tests.rescue.sample import ANSWERS, git

Printed = pytest.CaptureFixture[str]


@pytest.fixture(name="data")
def export_tables(app: Path, tmp_path: Path) -> list[Path]:
    """Export each table of the sample app, as a builder's Export button would."""
    folder = tmp_path / "exported"
    folder.mkdir()
    files = []
    with closing(sqlite3.connect(":memory:")) as database:
        database.executescript((app / "server" / "schema.sql").read_text("utf-8"))
        for table in ANSWERS["parts"]["tables"]:
            found = database.execute(f"select * from {table}")  # nosec B608
            rows = [[column[0] for column in found.description], *found]
            files.append(folder / f"{table}.csv")
            lines = [",".join(f'"{value}"' for value in row) for row in rows]
            files[-1].write_text("\n".join(lines), encoding="utf-8")
    return files


@pytest.fixture(name="kept")
def make_backup(app: Path, data: list[Path], tmp_path: Path) -> Path:
    """Return a whole backup of the sample app."""
    target = tmp_path / "kiln.zip"
    assert make(Wanted(app, named(data)), target).passed
    return target


def named(paths: list[Path]) -> tuple[tuple[str, Path], ...]:
    """Name each file after itself, as the command does."""
    return tuple(name_file(str(path)) for path in paths)


def small_app(folder: Path, **files: str) -> Path:
    """Write an app with these files, with _ in place of a dot."""
    app = folder / "small"
    app.mkdir()
    for key, text in files.items():
        (app / key.replace("_", ".")).write_text(text, encoding="utf-8")
    return app


def fingerprints(folder: Path) -> dict[str, str]:
    """Return what each file in a folder holds."""
    return {
        path.relative_to(folder).as_posix(): sha256(path.read_bytes()).hexdigest()
        for path in folder.rglob("*")
        if path.is_file()
    }


def change(kept: Path, name: str, text: bytes | None) -> None:
    """Rewrite a backup with one file in it changed, or taken out."""
    with zipfile.ZipFile(kept) as packed:
        held = {each: packed.read(each) for each in packed.namelist()}
    held |= {name: text or b""}
    with zipfile.ZipFile(kept, "w") as packed:
        for each, content in held.items():
            if each != name or text is not None:
                packed.writestr(each, content)


def reword(kept: Path, **parts: object) -> None:
    """Rewrite some parts of what a backup says about itself."""
    with zipfile.ZipFile(kept) as packed:
        contents = json.loads(packed.read("backup.json"))
    change(kept, "backup.json", json.dumps(contents | parts).encode())


def test_the_whole_app_comes_back(app: Path, kept: Path, tmp_path: Path) -> None:
    """Every byte, and a history that git can read."""
    empty = tmp_path / "empty"
    empty.mkdir()

    restore(kept, empty)

    assert fingerprints(empty / "app") == fingerprints(app)
    assert git(empty / "app", "log", "--format=%H") == git(app, "log", "--format=%H")
    assert git(empty / "app", "fsck", "--strict") == ""


def test_the_commands_keep_and_prove_it(
    app: Path, data: list[Path], tmp_path: Path, capsys: Printed
) -> None:
    """The way a skill uses it, from start to finish."""
    before = fingerprints(app)
    target = tmp_path / "new" / "kiln.zip"
    tables = [word for path in data for word in ("--data", str(path))]
    words = ["make", "--app", str(app), *tables, "--to", str(target)]

    assert rescue_backup.main(words) == 0
    made = capsys.readouterr().out
    assert rescue_backup.main(["prove", str(target)]) == 0
    proved = capsys.readouterr().out

    files = len(git(app, "ls-files").splitlines())
    assert made.startswith(f"Kept: {files} files of the app, with its history.\n")
    assert proved.startswith("Restored into an empty folder, and it matches: ")
    for text in (made, proved):
        assert "- data/members.csv, rows in each table: members 3\n" in text
        assert "- data/payments.csv, rows in each table: payments 2\n" in text
        assert "\nCompare each count with what the builder shows." in text
        assert "Not complete" not in text
    assert fingerprints(app) == before
    assert [path.name for path in target.parent.iterdir()] == [target.name]


def test_nothing_that_people_wrote_is_printed(kept: Path) -> None:
    """The answer goes into a chat, and the backup holds private words."""
    text = prove(kept).text

    assert [word for word in ("Ana", "555-", "left hand") if word in text] == []


def test_only_its_owner_can_read_it(kept: Path) -> None:
    """It holds the app's keys and people's information."""
    assert kept.stat().st_mode & 0o077 == 0


# The door stays shut


def test_a_table_without_a_file_keeps_the_door_shut(
    app: Path, data: list[Path], tmp_path: Path
) -> None:
    """The table that nobody exported is the one that gets lost."""
    target = tmp_path / "part.zip"

    made = make(Wanted(app, named(data[1:])), target)
    proved = prove(target)

    assert (made.passed, proved.passed) == (False, False)
    for text in (made.text, proved.text):
        assert "Not complete, so change nothing. Missing: bookings.\n" in text


def test_a_table_the_person_doesnt_need_opens_it(
    app: Path, data: list[Path], tmp_path: Path
) -> None:
    """They decide, and the backup remembers that it was left out."""
    target = tmp_path / "most.zip"

    assert make(Wanted(app, named(data[1:]), without=("Bookings",)), target).passed

    assert "- Left out on purpose: Bookings\n" in prove(target).text


def test_a_table_can_be_named_in_front_of_its_file(tmp_path: Path) -> None:
    """A builder calls its exports after the moment, and not after the table."""
    app = small_app(tmp_path, a_sql="create table members (id int);")
    export = tmp_path / "export 2026-12-24=1.csv"
    export.write_text("id\n1\n", encoding="utf-8")
    target = tmp_path / "small.zip"

    report = make(Wanted(app, (name_file(f"members={export}"),)), target)

    assert report.passed
    assert "- data/members.csv, rows in each table: members 1\n" in prove(target).text
    assert name_file(str(export)) == (export.name, export)


def test_a_file_with_the_sign_in_its_own_name_is_used_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It's there, so nobody meant a table."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "export=2026.csv").write_text("id\n", encoding="utf-8")

    assert name_file("export=2026.csv") == ("export=2026.csv", Path("export=2026.csv"))
    assert name_file("export=2027.csv") == ("export.csv", Path("2027.csv"))


def test_a_name_that_nothing_has_cant_be_left_out(app: Path, tmp_path: Path) -> None:
    """A slip there would leave out nothing, and look settled."""
    refused = refusal(Wanted(app, without=("paymets",)), tmp_path / "x.zip")

    assert "Nothing here is called paymets" in refused


@pytest.mark.parametrize("name", ["app/src/App.tsx", "data/members.csv"])
def test_one_changed_file_isnt_proof(kept: Path, name: str) -> None:
    """The names of what differs, and a clear stop."""
    change(kept, name, b"id\n1\n")

    report = prove(kept)

    assert not report.passed
    assert report.text.splitlines() == [
        "Not proved, so change nothing.",
        f"- {name} didn't come back as it was",
        *(["- data/members.csv has other rows than before"] * ("data" in name)),
    ]


def test_the_fingerprint_covers_the_whole_file(tmp_path: Path) -> None:
    """A change in the first few letters counts like any other."""
    app = small_app(tmp_path, a_js="hello")
    target = tmp_path / "small.zip"
    make(Wanted(app), target)

    with zipfile.ZipFile(target) as packed:
        held = json.loads(packed.read("backup.json"))["held"]

    assert held["app/a.js"] == ["file", sha256(b"hello").hexdigest()]


def test_other_rows_than_before_arent_proof(kept: Path) -> None:
    """The count is checked again from what came back."""
    reword(kept, rows={"data/members.csv": {"members": 4}})

    report = prove(kept)

    assert not report.passed
    assert "- data/members.csv has other rows than before" in report.text


@pytest.mark.parametrize(
    "damage",
    [
        lambda path: path.write_bytes(path.read_bytes()[:-100]),
        lambda path: path.write_bytes(b""),
        lambda path: change(path, "app/src/App.tsx", None),
        lambda path: change(path, "backup.json", None),
        lambda path: change(path, "backup.json", b"{"),
        lambda path: change(path, "backup.json", b"[]"),
        lambda path: change(path, "backup.json", b'{"held": {}}'),
        lambda path: reword(path, held=[]),
        lambda path: reword(path, held={"app": ["folder"]}),
        lambda path: reword(path, held={"app": ["folder", 1]}),
        lambda path: reword(path, rows=[]),
        lambda path: reword(path, rows={"data/members.csv": 3}),
        lambda path: reword(path, rows={"data/members.csv": {"members": "3"}}),
        lambda path: reword(path, rows={"data/members.csv": {"members": True}}),
        lambda path: reword(path, missing="members"),
        lambda path: reword(path, without=[1]),
    ],
    ids=[
        *("cut", "empty", "gone", "no list", "bad list", "wrong list", "short list"),
        *("held", "short pair", "wrong pair", "rows", "count", "word for a count"),
        *("yes for a count", "missing", "without"),
    ],
)
def test_a_damaged_backup_says_so(
    kept: Path, damage: Callable[[Path], None], capsys: Printed
) -> None:
    """It ends with a number of its own, because nothing was compared."""
    damage(kept)

    assert rescue_backup.main(["prove", str(kept)]) == 3

    assert capsys.readouterr().err == (
        "kiln.zip is damaged, or App Goblin didn't make it.\n"
    )


def test_a_flipped_bit_is_noticed(kept: Path) -> None:
    """A copy that went bad on a disk."""
    with zipfile.ZipFile(kept) as packed:
        entry = packed.getinfo("app/src/App.tsx")
    held = bytearray(kept.read_bytes())
    # The heading is 30 bytes and the name, and this is halfway through the rest.
    start = entry.header_offset + 30 + len(entry.filename)
    held[start + entry.compress_size // 2] ^= 0xFF
    kept.write_bytes(held)

    with pytest.raises(BackupError, match="is damaged"):
        prove(kept)


@pytest.mark.parametrize("path", ["../out.txt", "/out.txt", "app/link/out.txt"])
def test_a_backup_cant_write_outside_its_folder(tmp_path: Path, path: str) -> None:
    """Someone could hand over a file made to do harm."""
    (tmp_path / "outside").mkdir()
    held = {
        "app": ["folder", ""],
        "app/link": ["link", str(tmp_path / "outside")],
        path: ["file", ""],
    }
    contents = {"held": held, "rows": {}, "missing": [], "without": []}
    with zipfile.ZipFile(tmp_path / "bad.zip", "w") as packed:
        packed.writestr("backup.json", json.dumps(contents))
        packed.writestr(path, "x")
    (tmp_path / "empty").mkdir()

    with pytest.raises(BackupError):
        restore(tmp_path / "bad.zip", tmp_path / "empty")

    assert not list(tmp_path.rglob("out.txt"))


def test_only_restores_into_an_empty_folder(kept: Path) -> None:
    """Old files there could pass for restored ones."""
    with pytest.raises(BackupError, match="isn't empty"):
        restore(kept, kept.parent)


# What goes in


def test_links_programs_and_empty_folders_come_back(tmp_path: Path) -> None:
    """An app can need each of them to start."""
    app = small_app(tmp_path, run_sh="#!/bin/sh\n", notes_txt="x")
    os.utime(app / "notes.txt", (0, 0))
    (app / "run.sh").chmod(0o755)
    (app / "uploads").mkdir()
    (app / "latest").symlink_to("notes.txt")
    (app / "gone").symlink_to("/nowhere")
    (app / "folder").symlink_to("uploads")
    target, empty = tmp_path / "small.zip", tmp_path / "empty"
    empty.mkdir()

    assert make(Wanted(app), target).passed
    assert prove(target).passed
    restore(target, empty)

    assert os.access(empty / "app" / "run.sh", os.X_OK)
    assert not os.access(empty / "app" / "notes.txt", os.X_OK)
    assert (empty / "app" / "uploads").is_dir()
    links = {
        name: str((empty / "app" / name).readlink()) for name in ("latest", "gone")
    }
    assert links == {"latest": "notes.txt", "gone": "/nowhere"}


def test_the_apps_own_database_counts(tmp_path: Path) -> None:
    """A small app keeps its information right beside the code."""
    app = small_app(tmp_path, a_sql="create table members (id int);")
    fill_database(app / "kiln.db")
    before = fingerprints(app)
    target = tmp_path / "small.zip"

    report = make(Wanted(app), target)

    assert report.passed
    assert '- app/kiln.db, rows in each table: members 2, odd "name 1\n' in report.text
    assert prove(target).passed
    assert fingerprints(app) == before


def fill_database(path: Path) -> None:
    """Write a database that still has its newest rows in a file beside it."""
    source = path.with_name("source")
    with closing(sqlite3.connect(source)) as database:
        database.executescript(
            "pragma journal_mode = wal; create table members (id integer primary key"
            ' autoincrement); create table "odd ""name" (id int);'
            'insert into "odd ""name" values (1); insert into members values (1), (2);'
        )
        for ending in ("", "-wal"):
            shutil.copyfile(f"{source}{ending}", f"{path}{ending}")
    source.unlink()


def test_a_practice_database_doesnt_stand_in_for_the_real_one(tmp_path: Path) -> None:
    """The real rows are at the host, and the copy in the code is years old."""
    app = small_app(
        tmp_path,
        a_sql="create table members (id int);",
        b_js='const db = "https://kiln1234.supabase.co"',
    )
    fill_database(app / "practice.db")

    report = make(Wanted(app), tmp_path / "small.zip")

    assert not report.passed
    assert "Missing: members." in report.text


def test_a_database_with_no_known_table_is_missing_itself(tmp_path: Path) -> None:
    """Nothing says what's in it, so the person has to look."""
    app = small_app(tmp_path, b_js='const db = "https://kiln1234.supabase.co"')
    (tmp_path / "members.csv").write_text("id\n1\n", encoding="utf-8")

    alone = make(Wanted(app), tmp_path / "one.zip")
    with_data = make(
        Wanted(app, named([tmp_path / "members.csv"])), tmp_path / "two.zip"
    )

    assert "Missing: kiln1234.supabase.co." in alone.text
    assert with_data.passed


def test_an_app_with_no_code_is_kept_by_its_tables(tmp_path: Path) -> None:
    """Some builders give out the information and nothing else."""
    (tmp_path / "Member.csv").write_text("id\n1\n", encoding="utf-8")
    data = named([tmp_path / "Member.csv"])

    part = make(Wanted(None, data, tables=("Member", "Class")), tmp_path / "1.zip")
    whole = make(Wanted(None, data, tables=("Member",)), tmp_path / "2.zip")

    assert "Missing: Class." in part.text
    assert whole.passed
    assert whole.text.startswith("Kept: 0 files of the app, without its history.\n")


def test_a_dump_is_kept_and_doesnt_count(tmp_path: Path) -> None:
    """Only its own database can say whether it's whole."""
    app = small_app(tmp_path, a_sql="create table members (id int);")
    (tmp_path / "members.dump").write_bytes(b"PGDMP")

    report = make(
        Wanted(app, named([tmp_path / "members.dump"])), tmp_path / "small.zip"
    )

    assert "- data/members.dump: kept as it is." in report.text
    assert "Missing: members." in report.text


def test_a_damaged_database_in_the_app_is_kept_as_it_is(tmp_path: Path) -> None:
    """It's part of the app, and it mustn't stop the rest from being kept."""
    app = small_app(tmp_path, a_sql="create table members (id int);")
    (app / "old.db").write_bytes(b"SQLite format 3\0" + b"x" * 5000)
    target = tmp_path / "small.zip"

    report = make(Wanted(app, without=("members",)), target)

    assert "- app/old.db: kept as it is." in report.text
    assert prove(target).passed


def test_an_app_without_a_database_says_so(tmp_path: Path) -> None:
    """Someone who knows better can stop it there."""
    app = small_app(tmp_path, a_js="hello()")

    report = make(Wanted(app), tmp_path / "small.zip")

    assert report.passed
    assert "- No information from a database.\n" in report.text


# What it refuses


def refusal(wanted: Wanted, target: Path) -> str:
    """Return why a backup wasn't made, once it's known that nothing was left."""
    before = {*target.parent.iterdir()}
    with pytest.raises((BackupError, UnreadableTableError)) as caught:
        make(wanted, target)
    assert {*target.parent.iterdir()} == before
    return str(caught.value)


def test_refuses_a_place_that_changes_something(app: Path, kept: Path) -> None:
    """The app stays as it is, and so does an older backup."""
    before = kept.read_bytes()

    assert "outside the app's folder" in refusal(Wanted(app), app / "kiln.zip")
    assert "kiln.zip is there already" in refusal(Wanted(app), kept)
    assert "nothing to back up" in refusal(Wanted(None), kept.with_name("new.zip"))
    assert kept.read_bytes() == before


def test_refuses_a_copy_that_left_something_behind(app: Path, tmp_path: Path) -> None:
    """It would look whole until the day it's needed."""
    git(tmp_path, "clone", "--quiet", "--depth=1", app.as_uri(), "shallow")
    elsewhere = small_app(tmp_path, _git="gitdir: ../other")
    target = tmp_path / "x.zip"

    assert "newest part of the history" in refusal(Wanted(tmp_path / "shallow"), target)
    assert "history is in another folder" in refusal(Wanted(elsewhere), target)
    (elsewhere / ".git").unlink()
    note = "version https://git-lfs.github.com/spec/v1\n"
    (elsewhere / "video.mp4").write_text(note, encoding="utf-8")
    assert "video.mp4 is only a note" in refusal(Wanted(elsewhere), target)
    (elsewhere / "video.mp4").unlink()
    os.mkfifo(elsewhere / "pipe")
    assert "pipe isn't an ordinary file" in refusal(Wanted(elsewhere), target)


def test_refuses_two_files_with_one_name(tmp_path: Path) -> None:
    """One would take the other's place."""
    paths = named([tmp_path / "a" / "members.csv", tmp_path / "b" / "members.csv"])

    assert "Two files are called members.csv" in refusal(
        Wanted(None, paths), tmp_path / "x.zip"
    )


def test_refuses_a_name_that_cant_be_written_down(tmp_path: Path) -> None:
    """Such a file would be missing from the backup, without a word."""
    app = small_app(tmp_path)
    Path(os.fsdecode(bytes(app) + b"/\xff.txt")).write_text("x", encoding="utf-8")

    assert "can't be written down" in refusal(Wanted(app), tmp_path / "x.zip")


def test_a_file_it_cant_read_stops_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Printed
) -> None:
    """A backup with a hole in it is worse than none."""
    app = small_app(tmp_path, a_js="x")
    (app / "private").mkdir()
    real = os.scandir

    def refuse(path: Path) -> object:
        if Path(path).name == "private":
            raise PermissionError(13, "Permission denied", str(path))
        return real(path)

    monkeypatch.setattr(os, "scandir", refuse)
    target = tmp_path / "x.zip"

    assert rescue_backup.main(["make", "--app", str(app), "--to", str(target)]) == 3

    assert capsys.readouterr().err == f"{app / 'private'}: Permission denied.\n"
    assert not target.exists()


def test_a_write_that_fails_leaves_nothing(
    app: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Half a backup could be taken for a whole one."""

    def fail(*_: object) -> None:
        raise OSError(28, "No space left on device", "x")

    monkeypatch.setattr(zipfile.ZipFile, "write", fail)

    with pytest.raises(OSError, match="No space left"):
        make(Wanted(app), tmp_path / "x.zip")

    assert not list(tmp_path.iterdir())


# Counting rows


@pytest.mark.parametrize(
    ("name", "text", "count"),
    [
        ("a.csv", '\ufeffid,note\n1,"two\nlines"\n\n2,x\n', 2),
        ("a.csv", "id\n", 0),
        ("a.CSV", "id\n1\n", 1),
        ("a.csv", f"id\n{'x' * 200_000}\n", 1),
        ("a.json", '[{"id": 1}, {"id": 2}]', 2),
        ("a.json", "[]", 0),
        ("a.ndjson", '{"id": 1}\n\n{"id": 2}\n', 2),
        ("a.jsonl", '{"id": 1}', 1),
    ],
)
def test_counts_the_rows_in_a_file(
    tmp_path: Path, name: str, text: str, count: int
) -> None:
    """A row can hold a line break, and an empty line isn't a row."""
    (tmp_path / name).write_text(text, encoding="utf-8")

    assert count_rows(tmp_path / name) == {"a": count}


@pytest.mark.parametrize(
    ("name", "text", "why"),
    [
        ("a.csv", "", "it has no heading"),
        ("a.csv", "id,name\n1,Ana\n2\n", "row 2 has 1 values under 2 headings"),
        ("a.csv", 'id,name\n1,"Ana', "unexpected end of data"),
        ("a.json", '{"id": 1}', "it isn't a list of rows"),
        ("a.json", "[1]", "row 1 isn't a row of a table"),
        ("a.json", '[{"id": 1}', "Expecting"),
        ("a.ndjson", '{"id": 1}\n{"id"', "Expecting"),
        ("a.db", "SQLite format 3\0" + "x" * 5000, "not a database"),
    ],
)
def test_a_file_thats_cut_off_is_refused(
    tmp_path: Path, name: str, text: str, why: str
) -> None:
    """An export that stopped halfway looks fine from the outside."""
    (tmp_path / name).write_text(text, encoding="utf-8")

    with pytest.raises(UnreadableTableError, match=f"^{name} can't be read: .*{why}"):
        count_rows(tmp_path / name)


def test_a_damaged_database_is_refused(tmp_path: Path) -> None:
    """It opens, and its rows are gone."""
    path = tmp_path / "a.db"
    with closing(sqlite3.connect(path)) as database:
        database.execute("create table members (words text)")
        rows = [("x" * 200,)] * 200
        database.executemany("insert into members values (?)", rows)
        database.commit()
    held = path.read_bytes()
    path.write_bytes(held[:8192] + b"\7" * 4096 + held[12288:])

    with pytest.raises(UnreadableTableError, match=r"a\.db can't be read"):
        count_rows(path)
