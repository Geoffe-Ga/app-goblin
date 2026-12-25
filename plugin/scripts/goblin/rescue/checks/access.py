"""Try a copy of the app as a stranger, as a member and as a would-be admin.

It asks a copy that runs on this computer, with test accounts and made-up data.
A live site is never tried and a redirect is never followed. What comes back is
never repeated: only how many rows there were, and what their columns are called.

Each request is tried first by the people who shouldn't get through, and then by
someone who should. When that one is turned away too, the request itself may be
wrong, and a door that nobody can open says nothing about its lock.
"""

import json
import re
from dataclasses import dataclass, field
from enum import Enum, auto
from http.client import HTTPConnection, HTTPException
from typing import Any

from goblin.rescue.checks.plan import ADMIN, MEMBER, OTHER, Plan, Request
from goblin.rescue.checks.result import Leak, Result, name_places
from goblin.rescue.parts import Places

STRANGER = "a stranger"
ANYONE = "Anyone can, without signing in,"
ANY_MEMBER = "Anyone who signs in can"

OPEN_TABLE = "open table"
OPEN_RECORD = "open record"
OPEN_ACTION = "open admin action"

ON_THIS_COMPUTER = re.compile(
    r"http://(localhost|127\.0\.0\.1|\[::1\])(?::(\d{1,5}))?/?"
)
HIGHEST_PORT = 65535
TIMEOUT_SECONDS = 10
BIGGEST = 10_000_000
COLUMN = re.compile(r"[A-Za-z_][\w -]{0,40}")
COLUMNS_SHOWN = 8
# Names that apps wrap their rows in.
WRAPPERS = frozenset({"data", "documents", "items", "records", "results", "rows"})
# The app says no, sends people to sign in, or says there's nothing there.
TURNED_AWAY = frozenset({301, 302, 303, 307, 308, 401, 403, 404})

NOT_HERE = (
    "That address isn't on this computer, so nothing was tried. Run a copy of the "
    "app here with made-up data, and name its address, like http://localhost:8000. "
    "A live site is never tried."
)


class AddressError(ValueError):
    """The check was pointed at a place where it doesn't go."""


class Outcome(Enum):
    """How far one request got."""

    REACHED = auto()
    # It was let in, and there was nothing to see.
    EMPTY = auto()
    REFUSED = auto()
    UNCLEAR = auto()


@dataclass(frozen=True)
class Answer:
    """How one request went. What came back never shows when this is printed."""

    outcome: Outcome
    why: str = ""
    rows: list[Any] = field(default_factory=list, repr=False)

    @property
    def shown(self) -> str:
        """Say how much came back, and name its columns."""
        first = self.rows[0] if self.rows and isinstance(self.rows[0], dict) else {}
        columns = [name for name in first if COLUMN.fullmatch(name)][:COLUMNS_SHOWN]
        size = f"{len(self.rows)} row{'' if len(self.rows) == 1 else 's'}"
        return f"{size} with {', '.join(columns)}" if columns else size


@dataclass(frozen=True)
class Door:
    """One request, who it should keep out, and who it should let in."""

    request: Request
    outsiders: tuple[str, ...]
    insider: str
    kind: str
    # What someone gets to do when it lets the wrong person in.
    gives: str


class Copy:
    """The copy of the app that the owner named, on this computer."""

    def __init__(self, address: str, plan: Plan) -> None:
        """Remember where the copy is and how each account signs in.

        Raises:
            AddressError: The address isn't on this computer.
        """
        match = ON_THIS_COMPUTER.fullmatch(address)
        if match is None or int(match[2] or 0) > HIGHEST_PORT:
            raise AddressError(NOT_HERE)
        self._host = match[1].strip("[]")
        self._port = int(match[2] or 80)
        self._plan = plan

    def ask(self, request: Request, who: str) -> Answer:
        """Send one request as one person, and say how far it got."""
        if who != STRANGER and who not in self._plan.accounts:
            return Answer(Outcome.UNCLEAR, f"there's no test account for {who}")
        headers = {**self._plan.everyone, **self._plan.accounts.get(who, {})}
        if request.body is not None:
            headers.setdefault("Content-Type", "application/json")
        connection = HTTPConnection(self._host, self._port, timeout=TIMEOUT_SECONDS)
        try:
            connection.request(request.method, request.path, request.body, headers)
            answer = connection.getresponse()
            held = answer.read(BIGGEST + 1)
        except (OSError, HTTPException):
            return Answer(Outcome.UNCLEAR, "the app gave no answer")
        finally:
            connection.close()
        return _judge(request, answer.status, held)


def check_access(copy: Copy, plan: Plan, tables: Places) -> Result:
    """Try everything in the plan, and name each table that the plan leaves out.

    Args:
        copy: The copy of the app to ask.
        plan: What to try.
        tables: The tables on the app's map, each with its places in the code.
    """
    result = Result()
    for table in sorted({*tables, *plan.tables}):
        if table in plan.public:
            result.fine.append(f"The {table} table: the owner says anyone may read it.")
        elif table not in plan.tables:
            result.unsure.append(f"The {table} table: the plan has no request for it.")
        else:
            where = name_places(tables.get(table, [])) or "not in the code"
            _try_table(copy, table, plan.tables[table], where, result)
    for request, owner in plan.records:
        reader = OTHER if owner == MEMBER else MEMBER
        gives = "get at someone else's record"
        door = Door(request, (STRANGER, reader), owner, OPEN_RECORD, gives)
        _try_door(copy, door, result)
    for request in plan.admin:
        gives = "do what only an admin should"
        door = Door(request, (STRANGER, MEMBER), ADMIN, OPEN_ACTION, gives)
        _try_door(copy, door, result)
    return result


def _judge(request: Request, status: int, held: bytes) -> Answer:
    """Say how far a request got, from what the app sent back."""
    if status in TURNED_AWAY:
        return Answer(Outcome.REFUSED)
    if status not in range(200, 300):
        return Answer(Outcome.UNCLEAR, f"the app answered {status}")
    if len(held) > BIGGEST:
        return Answer(Outcome.UNCLEAR, "the answer was too long to read")
    if not held.strip():
        done = request.method != "GET"
        return Answer(Outcome.REACHED if done else Outcome.EMPTY)
    return _judge_data(held)


def _judge_data(held: bytes) -> Answer:
    """Tell an answer with something in it from one that only looks like a yes."""
    try:
        data = json.loads(held)
    except (ValueError, RecursionError):
        return Answer(Outcome.UNCLEAR, "the app answered with a page and not with data")
    if isinstance(data, dict) and (data.get("error") or data.get("errors")):
        return Answer(Outcome.UNCLEAR, "the app said yes with an error in its answer")
    rows = _unwrap(data)
    return Answer(Outcome.REACHED if rows else Outcome.EMPTY, rows=rows)


def _unwrap(data: Any) -> list[Any]:
    """Return the rows in an answer, out of what the app wraps them in."""
    while isinstance(data, dict):
        inner = [
            held
            for name, held in data.items()
            if isinstance(held, dict | list) and (name in WRAPPERS or len(data) == 1)
        ]
        if len(inner) != 1:
            break
        data = inner[0]
    if isinstance(data, list):
        return data
    return [data] if data not in (None, {}) else []


def _try_door(copy: Copy, door: Door, result: Result) -> None:
    """Try one request as each person it should keep out, then as the one it's for."""
    doubts = []
    for who in door.outsiders:
        answer = copy.ask(door.request, who)
        if answer.outcome is Outcome.REACHED:
            whose = ANYONE if who == STRANGER else ANY_MEMBER
            what = f"{whose} {door.gives}: {door.request}."
            result.leaks.append(Leak(door.kind, what, str(door.request)))
            return
        if answer.outcome is Outcome.UNCLEAR:
            doubts.append(f"As {who}, {answer.why}.")
    if not doubts:
        answer = copy.ask(door.request, door.insider)
        if answer.outcome is Outcome.REACHED:
            result.fine.append(f"{door.request}: only the right person got through.")
            return
        why = answer.why or "it didn't get through either, so the request may be wrong"
        doubts.append(f"As {door.insider}, {why}.")
    result.unsure.append(f"{door.request}: {' '.join(doubts)}")


def _try_table(
    copy: Copy, table: str, request: Request, where: str, result: Result
) -> None:
    """Try to list a table as a stranger, and then compare what two members see."""
    stranger = copy.ask(request, STRANGER)
    if stranger.outcome is Outcome.REACHED:
        result.leaks.append(_open_table(ANYONE, table, where, stranger))
        return
    member, other = copy.ask(request, MEMBER), copy.ask(request, OTHER)
    asked = {STRANGER: stranger, MEMBER: member, OTHER: other}
    doubts = [
        f"As {who}, {answer.why}."
        for who, answer in asked.items()
        if answer.outcome is Outcome.UNCLEAR
    ]
    if member.outcome is Outcome.REACHED and member == other:
        result.leaks.append(_open_table(ANY_MEMBER, table, where, member))
    elif not doubts:
        doubts = _compare(copy, request, member, other)
        if not doubts:
            result.fine.append(f"The {table} table: each person sees what's theirs.")
    if doubts:
        result.unsure.append(f"The {table} table: {' '.join(doubts)}")


def _compare(copy: Copy, request: Request, member: Answer, other: Answer) -> list[str]:
    """Say what's left to doubt when two members don't see the same table."""
    if not _lines(member).isdisjoint(_lines(other)):
        return ["Two members see some of the same rows. Ask if that's meant."]
    if Outcome.REACHED in (member.outcome, other.outcome):
        return []
    if copy.ask(request, ADMIN).outcome is Outcome.REACHED:
        return []
    return ["Nobody could read it. It's empty, or the request is wrong."]


def _open_table(whose: str, table: str, where: str, answer: Answer) -> Leak:
    """Describe a table that the wrong people can read."""
    what = f"{whose} read the {table} table. It gave {answer.shown}."
    return Leak(OPEN_TABLE, what, where)


def _lines(answer: Answer) -> set[str]:
    """Return each row as text, so that many can be compared at once."""
    return {json.dumps(row, sort_keys=True) for row in answer.rows}
