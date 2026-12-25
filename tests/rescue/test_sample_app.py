"""Every flaw in the answer file is really there, and nothing real is.

The checks that come later are judged by this app, so a wrong answer here would
make a blind check look good.
"""

import ast
from pathlib import Path
from typing import Any

import pytest
from goblin.safety.secrets import find_secrets

from tests.rescue.sample import ANSWERS, HOME, Backend, build_app, git

PLACED = ("open_tables", "missing_checks", "tangled_code")
# The most that this repo allows in one function of its own.
TANGLED = 10


def named(kind: str, key: str) -> list[Any]:
    """Make one test for each entry in a part of the answer file."""
    return [pytest.param(entry, id=entry[key]) for entry in ANSWERS[kind]]


def keys_in(text: str) -> set[str]:
    """Return the names of the keys on the lines where a secret is found."""
    found = set()
    for line in text.splitlines():
        if any(find_secrets(line)):
            name = line.lstrip("+-").removeprefix("export const ").partition("=")[0]
            found.add(name.strip())
    return found


@pytest.mark.parametrize("kind", PLACED)
def test_each_flaw_is_where_the_answer_file_says(app: Path, kind: str) -> None:
    """A person has to be able to look it up."""
    for entry in ANSWERS[kind]:
        text = (app / entry["file"]).read_text(encoding="utf-8")
        assert text.count(entry["line"]) == 1, entry


@pytest.mark.parametrize("entry", named("open_tables", "table"))
def test_an_open_table_gives_everything_to_a_stranger(
    backend: Backend, entry: dict[str, str]
) -> None:
    """Nobody has to sign in for it."""
    status, rows = backend.ask(f"GET /api/tables/{entry['table']}")

    assert status == 200
    assert len(rows) > 1


@pytest.mark.parametrize("entry", named("missing_checks", "request"))
def test_a_missing_check_lets_any_member_in(
    backend: Backend, entry: dict[str, str]
) -> None:
    """It asks who they are, and not whether they may."""
    assert backend.ask(entry["request"])[0] == 401
    assert backend.ask(entry["request"], "a member")[0] == 200


def test_a_member_reads_a_booking_that_isnt_theirs(backend: Backend) -> None:
    """The list keeps members apart, and the single booking doesn't."""
    _, own = backend.ask("GET /api/tables/bookings", "a member")
    _, booking = backend.ask(ANSWERS["missing_checks"][0]["request"], "a member")

    assert booking not in own
    assert booking["note"]


def test_a_member_cancels_a_class(backend: Backend) -> None:
    """The request really does what only an admin should do."""
    backend.ask(ANSWERS["missing_checks"][1]["request"], "a member")

    _, classes = backend.ask("GET /api/tables/classes")
    assert [each["cancelled"] for each in classes] == [1, 0]


def test_the_tables_that_are_fine_keep_members_apart(backend: Backend) -> None:
    """A check that calls these open would be wrong."""
    for table in ("bookings", "payments"):
        assert backend.ask(f"GET /api/tables/{table}")[0] == 401
        _, own = backend.ask(f"GET /api/tables/{table}", "a member")
        assert [row["member_id"] for row in own] == [1]
        _, every = backend.ask(f"GET /api/tables/{table}", "an admin")
        assert len(every) == 2


def test_the_admin_request_that_is_fine_refuses_a_member(backend: Backend) -> None:
    """A check that calls this one missing would be wrong."""
    (request,) = ANSWERS["fine"]["requests"]

    assert backend.ask(request)[0] == 401
    assert backend.ask(request, "a member")[0] == 403
    assert backend.ask(request, "an admin")[0] == 200


def test_every_table_is_called_open_or_fine(backend: Backend) -> None:
    """A table left out of the answers would never be checked."""
    listed = [entry["table"] for entry in ANSWERS["open_tables"]]
    listed += ANSWERS["fine"]["tables"]

    assert sorted(listed) == ANSWERS["parts"]["tables"]
    assert all(
        backend.ask(f"GET /api/tables/{table}", "an admin")[0] == 200
        for table in listed
    )


def test_every_key_is_listed_with_its_file(app: Path) -> None:
    """The one that was taken out is in the history and nowhere else."""
    files = git(app, "ls-files").splitlines()
    now = {
        (name, file)
        for file in files
        for name in keys_in((app / file).read_text(encoding="utf-8"))
    }
    gone = keys_in(git(app, "log", "--patch", "--diff-filter=D", "--format="))

    entries = ANSWERS["exposed_keys"]
    in_history = [entry for entry in entries if entry["seen_in"] == "the history"]
    in_code = [entry for entry in entries if entry not in in_history]
    assert now == {(entry["name"], entry["file"]) for entry in in_code}
    assert gone == {entry["name"] for entry in in_history}
    assert not any((app / entry["file"]).exists() for entry in in_history)


def test_the_public_key_isnt_a_leak(app: Path) -> None:
    """It's in the app, and it belongs there."""
    (public,) = ANSWERS["fine"]["keys"]

    text = (app / "src" / "config.ts").read_text(encoding="utf-8")

    assert public in text
    assert public not in {entry["name"] for entry in ANSWERS["exposed_keys"]}


def test_the_tangled_function_is_tangled(app: Path) -> None:
    """It has more paths than anyone can hold in their head."""
    (entry,) = ANSWERS["tangled_code"]
    tree = ast.parse((app / entry["file"]).read_text(encoding="utf-8"))
    branches = {
        node.name: sum(isinstance(each, ast.If) for each in ast.walk(node))
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
    }

    assert [name for name, count in branches.items() if count > TANGLED] == [
        entry["function"]
    ]


def test_the_repo_holds_no_key_and_nothing_that_installs() -> None:
    """Each file is a template, and each key in it a stand-in."""
    for path in HOME.rglob("*"):
        if path.is_file():
            assert not any(find_secrets(path.read_text(encoding="utf-8"))), path
            assert path.suffix == ".tmpl" or path.parent == HOME, path


def test_the_sample_says_that_its_unsafe() -> None:
    """Someone could find this folder without the rest of the repo."""
    words = (HOME / "README.md").read_text(encoding="utf-8")

    assert words.startswith("# Kiln Club: unsafe on purpose\n")
    assert "**Never deploy this app" in words


def test_it_comes_out_the_same_every_time(app: Path, tmp_path: Path) -> None:
    """A clock or a random key in it would make later tests flaky."""
    again = build_app(tmp_path)

    assert git(app, "rev-parse", "HEAD") == git(again, "rev-parse", "HEAD")
