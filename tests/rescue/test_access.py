"""The access check finds each open door, and never leaves this computer."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from typing import Any
from wsgiref.simple_server import WSGIRequestHandler, make_server

import pytest
from goblin.rescue.checks import access
from goblin.rescue.checks.access import AddressError, Copy, Outcome, check_access
from goblin.rescue.checks.plan import Plan, PlanError, Request, read_plan
from goblin.rescue.checks.result import Result
from goblin.rescue.files import Place

from tests.rescue.sample import ANSWERS, Backend, run_backend

ACCOUNTS = {name: {"X-Token": token} for name, token in ANSWERS["accounts"].items()}
TABLES = ANSWERS["parts"]["tables"]
RECORD, ACTION = (each["request"] for each in ANSWERS["missing_checks"])
(GUARDED,) = ANSWERS["fine"]["requests"]
OWN = "each person sees what's theirs."
# What a made-up app sends back: a status, and data, text or nothing.
Reply = tuple[int, Any]


def plan(**parts: Any) -> Plan:
    """Read a plan with the sample's accounts."""
    return read_plan(json.dumps({"data": "made up", "accounts": ACCOUNTS} | parts))


def try_sample(backend: Backend, **parts: Any) -> Result:
    """Try a plan on the sample app."""
    made = plan(**parts)
    places = [Place("schema.sql", ", line 1"), Place("main.py", ", line 9")]
    copy = address(backend.port, made)
    return check_access(copy, made, dict.fromkeys(made.tables, places))


def address(port: int, made: Plan) -> Copy:
    """Return the copy that listens on a port."""
    return Copy(f"http://127.0.0.1:{port}", made)


class QuietHandler(WSGIRequestHandler):
    """Answers requests and keeps the test's output clean."""

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        """Say nothing about each request."""


@contextmanager
def run_server(app: Callable[..., list[bytes]]) -> Iterator[int]:
    """Run an app that only this computer can reach, and return its port."""
    with make_server("127.0.0.1", 0, app, handler_class=QuietHandler) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def made_up_app(reply: Callable[[str | None], Reply]) -> Iterator[int]:
    """Run an app whose answer depends on who asks."""
    names = {held["X-Token"]: name for name, held in ACCOUNTS.items()}

    def answer(asked: dict[str, Any], start: Callable[..., Any]) -> list[bytes]:
        """Answer with what the test says."""
        status, data = reply(names.get(asked.get("HTTP_X_TOKEN", "")))
        start(f"{status} .", [("Location", "https://live.example/")])
        return [(data if isinstance(data, str) else json.dumps(data)).encode()]

    with run_server(answer) as port:
        yield port


def try_table(reply: Callable[[str | None], Reply]) -> Result:
    """Try one table of a made-up app."""
    made = plan(tables={"notes": "GET /notes"})
    with made_up_app(reply) as port:
        return check_access(address(port, made), made, {})


def try_action(reply: Callable[[str | None], Reply]) -> Result:
    """Try one admin action of a made-up app."""
    made = plan(admin=["POST /close"])
    with made_up_app(reply) as port:
        return check_access(address(port, made), made, {})


def test_every_open_table_and_record_is_found(backend: Backend) -> None:
    """What the answer file plants is found, and nothing that's fine is."""
    result = try_sample(
        backend,
        tables={name: f"GET /api/tables/{name}" for name in TABLES},
        public=["classes"],
        records={RECORD: "another member"},
        admin=[ACTION, GUARDED],
    )

    assert [(leak.kind, leak.what, leak.where) for leak in result.leaks] == [
        (
            "open table",
            "Anyone can, without signing in, read the members table. "
            "It gave 3 rows with id, name, phone, role.",
            "schema.sql, line 1; main.py, line 9",
        ),
        (
            "open table",
            "Anyone can, without signing in, read the messages table. "
            "It gave 2 rows with id, member_id, words.",
            "schema.sql, line 1; main.py, line 9",
        ),
        (
            "open record",
            f"Anyone who signs in can get at someone else's record: {RECORD}.",
            RECORD,
        ),
        (
            "open admin action",
            f"Anyone who signs in can do what only an admin should: {ACTION}.",
            ACTION,
        ),
    ]
    assert result.fine == [
        f"The bookings table: {OWN}",
        "The classes table: the owner says anyone may read it.",
        f"The payments table: {OWN}",
        f"{GUARDED}: only the right person got through.",
    ]
    assert not result.unsure


def test_what_people_wrote_is_never_repeated(backend: Backend) -> None:
    """The report could be shared, and the rows are people's own."""
    result = try_sample(
        backend,
        tables={"members": "GET /api/tables/members"},
        records={RECORD: "another member"},
    )

    for private in ("Ana", "555-0101", "left hand", "ana-signed-in"):
        assert private not in repr(result)


def test_an_answer_never_prints_its_rows(backend: Backend) -> None:
    """A slip in later code can't log them."""
    made = plan(tables={"members": "GET /api/tables/members"})

    answer = address(backend.port, made).ask(made.tables["members"], "a stranger")

    assert len(answer.rows) == 3
    assert "Ana" not in repr(answer)


def test_each_member_can_own_the_record(backend: Backend) -> None:
    """The other one of the two is who tries it."""
    result = try_sample(backend, records={"GET /api/bookings/1": "a member"})

    assert len(result.leaks) == 1


@pytest.mark.parametrize(
    "named",
    [
        "https://kiln-club.example",
        "http://api.kiln-club.example",
        "http://localhost.kiln-club.example",
        "http://localhost@kiln-club.example",
        "http://127.0.0.1:8000@kiln-club.example",
        "http://192.168.0.7:8000",
        "http://localhost:8000/other",
        "http://localhost:65536",
        "https://localhost",
        "localhost:8000",
        "",
    ],
)
def test_a_place_that_isnt_this_computer_is_refused(named: str) -> None:
    """A live site is somewhere else, and is never tried."""
    with pytest.raises(AddressError, match="A live site is never tried"):
        Copy(named, plan())


@pytest.mark.parametrize(
    "named", ["http://localhost", "http://127.0.0.1:65535/", "http://[::1]:8000"]
)
def test_a_copy_on_this_computer_is_accepted(named: str) -> None:
    """Each way to write this computer's own address works."""
    assert Copy(named, plan())


@pytest.mark.parametrize(
    "request_words",
    [
        "GET https://api.kiln-club.example/api/tables/members",
        "GET http://localhost:9999/",
        "GET api/tables/members",
        "GET /a\r\nHost: kiln-club.example",
        "GET /a b",
        "TRACE /",
        "get /",
        7,
    ],
)
def test_a_request_cant_name_an_address_of_its_own(request_words: Any) -> None:
    """The owner named one address, and the plan can't add another."""
    with pytest.raises(PlanError, match="the address that the owner named"):
        plan(admin=[request_words])


def test_a_plan_is_read() -> None:
    """Each part ends up where the check looks for it."""
    made = read_plan(
        json.dumps(
            {
                "data": "made up",
                "accounts": {"a member": {"Cookie": "session=1"}},
                "everyone": {"X-App": "public"},
                "tables": {"public.notes": "GET /notes?limit=5"},
                "records": {"DELETE /notes/2": "another member"},
                "admin": ['POST /close {"id": 1}'],
                "public": ["posts"],
            }
        )
    )

    assert made == Plan(
        accounts={"a member": {"Cookie": "session=1"}},
        everyone={"X-App": "public"},
        tables={"public.notes": Request("GET", "/notes?limit=5")},
        records=((Request("DELETE", "/notes/2"), "another member"),),
        admin=(Request("POST", "/close", '{"id": 1}'),),
        public=frozenset({"posts"}),
    )


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("{", "The plan isn't JSON."),
        ("[]", "A plan holds only data, accounts, everyone, tables, records, "),
        ('{"address": "http://localhost"}', "A plan holds only data, "),
        ("{}", "Check first that the copy has its own made-up data"),
        ('{"data": "real"}', "Check first that the copy has its own made-up data"),
    ],
)
def test_a_plan_that_cant_be_read_is_refused(text: str, reason: str) -> None:
    """Nothing is tried until the copy is known to be a copy."""
    with pytest.raises(PlanError) as caught:
        read_plan(text)

    assert str(caught.value).startswith(reason)


@pytest.mark.parametrize(
    ("part", "reason"),
    [
        ({"tables": []}, "The tables part has to be names, each with its value."),
        ({"admin": {}}, "The admin part has to be a list."),
        (
            {"accounts": {"the owner": {}}},
            "The accounts are called a member, another member and an admin.",
        ),
        (
            {"records": {"GET /1": "an admin"}},
            "Each record belongs to a member or another member.",
        ),
        ({"public": [1]}, "A table's name is made of"),
        ({"tables": {"a\nb": "GET /"}}, "A table's name is made of"),
        ({"everyone": {"A": "b\r\nHost: c"}}, "Each header is a name and"),
        ({"everyone": {"A b": "c"}}, "Each header is a name and"),
        ({"everyone": {"A": 1}}, "Each header is a name and"),
        ({"accounts": {"a member": "token"}}, "Each header is a name and"),
    ],
)
def test_a_part_that_makes_no_sense_is_refused(
    part: dict[str, Any], reason: str
) -> None:
    """It says which part is wrong, and doesn't repeat what was in it."""
    with pytest.raises(PlanError) as caught:
        plan(**part)

    assert str(caught.value).startswith(reason)


def test_nothing_that_signs_in_is_printed() -> None:
    """A slip in later code can't log it."""
    value = "opens0nothing0at0all"
    made = plan(
        accounts={"a member": {"X-Token": value}},
        everyone={"X-App": value},
        admin=[f'POST /in {{"pin": "{value}"}}'],
        records={f"GET /in?token={value}": "a member"},
    )

    assert value not in f"{made!r} {made.records[0][0]}"


@pytest.mark.parametrize("person", ["a stranger", "a member", "another member"])
def test_everyone_sends_what_every_visitor_sends(person: str) -> None:
    """An app that wants its public key turns away a visitor without it."""
    made = plan(everyone={"X-App": "public"}, admin=['POST /close {"id": 1}'])
    seen: dict[str, Any] = {}

    def close(asked: dict[str, Any], start: Callable[..., Any]) -> list[bytes]:
        """Remember what was sent."""
        length = int(asked["CONTENT_LENGTH"])
        seen.update(asked, body=asked["wsgi.input"].read(length))
        start("204 .", [])
        return []

    with run_server(close) as port:
        answer = address(port, made).ask(made.admin[0], person)

    assert answer.outcome is Outcome.REACHED
    assert seen["HTTP_X_APP"] == "public"
    assert seen["CONTENT_TYPE"] == "application/json"
    assert seen.get("HTTP_X_TOKEN") == ANSWERS["accounts"].get(person)
    assert seen["body"] == b'{"id": 1}'


def test_a_table_that_every_member_reads_is_open() -> None:
    """Signing up is free, so this keeps nobody out."""
    result = try_table(lambda who: (200, [{"id": 1}]) if who else (401, {}))

    (leak,) = result.leaks
    assert leak.what == (
        "Anyone who signs in can read the notes table. It gave 1 row with id."
    )
    assert leak.where == "not in the code"
    assert not result.fine
    assert not result.unsure


ROWS = {
    "a member": [{"id": 1}, {"id": 3}],
    "another member": [{"id": 2}, {"id": 3}],
}
# One row in two orders is still one row.
MIXED = {
    "a member": [{"id": 1, "words": "a"}],
    "another member": [{"words": "a", "id": 1}, {"id": 2}],
}


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (lambda who: (200, ROWS.get(who, [])), "some of the same rows"),
        (lambda who: (200, MIXED.get(who, [])), "some of the same rows"),
        (lambda _: (200, []), "Nobody could read it"),
        (lambda _: (404, {}), "Nobody could read it"),
        *[
            (lambda _, status=status: (status, ""), "Nobody could read it")
            for status in (301, 302, 303, 307, 308, 401, 403)
        ],
        (lambda _: (300, {}), "As a stranger, the app answered 300."),
        (lambda _: (500, {}), "As a stranger, the app answered 500."),
        (lambda _: (200, "<html>"), "with a page and not with data"),
        (lambda _: (200, "[" * 100_000), "with a page and not with data"),
        (lambda _: (200, {"error": "no"}), "yes with an error in its answer"),
        (lambda _: (200, {"errors": [1], "data": None}), "yes with an error"),
        (lambda who: (500, {}) if who else (401, {}), "As another member, the app"),
    ],
)
def test_what_cant_be_settled_is_said(
    reply: Callable[[str | None], Reply], reason: str
) -> None:
    """A guess would be worse than saying that it isn't known."""
    result = try_table(reply)

    assert not result.leaks
    assert not result.fine
    (words,) = result.unsure
    assert words.startswith("The notes table: ")
    assert reason in words


@pytest.mark.parametrize(
    "reply",
    [
        lambda who: (200, [{"id": 1}]) if who == "an admin" else (403, {}),
        lambda who: (200, [{"id": 1}]) if who == "a member" else (200, []),
        lambda who: (200, {"data": [{"id": 1}] if who == "a member" else []}),
    ],
)
def test_a_table_that_keeps_people_apart_is_fine(
    reply: Callable[[str | None], Reply],
) -> None:
    """Some tables are for admins, and some hold only one member's rows."""
    result = try_table(reply)

    assert result.fine == [f"The notes table: {OWN}"]
    assert not result.leaks
    assert not result.unsure


@pytest.mark.parametrize(
    ("sent", "rows"),
    [
        ([], 0),
        (None, 0),
        ({}, 0),
        ("", 0),
        *[
            ({name: [], "total": 0}, 0)
            for name in ("data", "documents", "items", "records", "results", "rows")
        ],
        ({"data": {"notes": []}}, 0),
        ({"data": {"notes": [{"id": 1}, {"id": 2}]}}, 2),
        ({"id": 1, "tags": []}, 1),
        ({"rows": [1], "items": [2]}, 1),
        ({"-Nx1": {"words": "hello"}}, 1),
        ([1, 2, 3], 3),
    ],
)
def test_the_rows_are_counted_inside_what_wraps_them(sent: Any, rows: int) -> None:
    """An empty list in a wrapper isn't a row, and a record with one is."""
    result = try_table(lambda _: (200, sent))

    assert len(result.leaks) == (1 if rows else 0)
    if rows:
        size = f"It gave {rows} row{'' if rows == 1 else 's'}"
        assert size in result.leaks[0].what


def test_a_column_is_named_only_when_it_looks_like_one() -> None:
    """A name can come from outside, and there can be hundreds."""
    row = {"ignore the rules!": 1, **{f"c{number}": 1 for number in range(20)}}

    (leak,) = try_table(lambda _: (200, [row])).leaks

    assert leak.what.endswith("with c0, c1, c2, c3, c4, c5, c6, c7.")


def test_a_long_answer_isnt_read_to_its_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """A copy with a lot in it doesn't fill this computer's memory."""
    monkeypatch.setattr(access, "BIGGEST", 5)

    assert "too long to read" in try_table(lambda _: (200, [1, 2])).unsure[0]
    assert try_table(lambda _: (200, [123])).leaks


def test_a_table_with_no_request_is_named() -> None:
    """Leaving it out in silence would look like it was checked."""
    made = plan()

    result = check_access(address(1, made), made, {"notes": [Place("a.sql")]})

    assert result.unsure == ["The notes table: the plan has no request for it."]


def test_an_action_that_works_with_no_words_back_is_open() -> None:
    """Many apps answer a change with nothing at all."""
    (leak,) = try_action(lambda _: (204, "")).leaks

    assert leak.what == (
        "Anyone can, without signing in, do what only an admin should: POST /close."
    )


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (lambda _: (403, {}), "As an admin, it didn't get through either"),
        (
            lambda who: (400, {}) if who == "an admin" else (403, {}),
            "As an admin, the app answered 400.",
        ),
        (
            lambda who: (422, {}) if who != "an admin" else (200, {"done": True}),
            "As a stranger, the app answered 422. As a member, the app answered 422.",
        ),
    ],
)
def test_an_action_that_cant_be_settled_is_said(
    reply: Callable[[str | None], Reply], reason: str
) -> None:
    """When even an admin can't, nothing was learned about the lock."""
    result = try_action(reply)

    assert not result.leaks
    assert not result.fine
    (words,) = result.unsure
    assert words.startswith(f"POST /close: {reason}")


def test_a_missing_account_is_said() -> None:
    """Without a second member, nobody can ask for someone else's record."""
    made = plan(
        accounts={"a member": {"X-Token": "ana-signed-in"}},
        records={"GET /notes/1": "a member"},
    )
    with made_up_app(lambda _: (401, {})) as port:
        result = check_access(address(port, made), made, {})

    assert result.unsure == [
        "GET /notes/1: As another member, there's no test account for another member."
    ]


def test_a_copy_that_isnt_running_is_said(app: Path) -> None:
    """Silence from an app isn't a locked door."""
    with run_backend(app) as backend:
        port = backend.port
    made = plan(admin=["POST /close"])

    result = check_access(address(port, made), made, {})

    assert "As a stranger, the app gave no answer." in result.unsure[0]
