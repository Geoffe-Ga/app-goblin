"""Read the plan of what to try on a copy of the app, and refuse one that strays.

The plan is JSON with these parts, and all but the first can be left out:

    data      "made up", once the copy is known to have no real data behind it
    accounts  the headers that sign in "a member", "another member" and "an admin"
    everyone  headers that every visitor's browser sends, like an app's public key
    tables    the request that lists each table
    records   a request for one record, and which member it belongs to
    admin     requests that only an admin may make
    public    the tables that the owner says anyone may read
    start     how to start a copy, which only the repair needs
    visits    what people do in the app, which only the repair needs

Some databases answer a change that touched nothing the same way as one that
worked. Where the copy can be asked to send back what changed, everyone asks so.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from goblin.safety.quote import show_hidden
from goblin.safety.secrets import hide

MEMBER = "a member"
OTHER = "another member"
ADMIN = "an admin"

NAMED = ("accounts", "everyone", "tables", "records")
LISTED = ("admin", "public")
# goblin.rescue.repair.behavior reads these two.
LATER = ("start", "visits")
# A method and a path, then a body in JSON where the request needs one.
REQUEST = re.compile(r"(GET|POST|PUT|PATCH|DELETE) (/[!-~]*)(?: ([{\[].*))?")
TABLE = re.compile(r"[\w.-]{1,100}")
HEADER = re.compile(r"[A-Za-z0-9-]{1,100}")
HEADER_VALUE = re.compile(r"[ -~]{1,8000}")

MADE_UP = "made up"
REAL_DATA = (
    "Check first that the copy has its own made-up data, and then say so in the "
    f'plan with "data": "{MADE_UP}". A copy that still opens the real database '
    "would change what real people have."
)
NOT_JSON = "The plan isn't JSON."
PARTS = ("data", *NAMED, *LISTED, *LATER)
ONLY = f"A plan holds only {', '.join(PARTS)}."
NOT_A_TABLE = "A table's name is made of letters, digits, dots and dashes."
NOT_A_HEADER = "Each header is a name and one line of plain letters."
ELSEWHERE = (
    "Each request is a method and a path, like GET /api/bookings/2. It goes to the "
    "address that the owner named, and nowhere else."
)


class PlanError(ValueError):
    """The plan of what to try doesn't make sense."""


@dataclass(frozen=True)
class Request:
    """One request, as the plan has it."""

    method: str
    # A path can hold a key, so it's printed only with str().
    path: str = field(repr=False)
    body: str | None = field(default=None, repr=False)

    def __str__(self) -> str:
        """Return the request on one line, with no key and nothing hidden in it."""
        return f"{self.method} {show_hidden(hide(self.path))}"


@dataclass(frozen=True)
class Plan:
    """What to try, and what the owner says each person may do."""

    # What signs an account in stays out of anything that's printed.
    accounts: Mapping[str, Mapping[str, str]] = field(repr=False)
    everyone: Mapping[str, str] = field(repr=False)
    tables: Mapping[str, Request]
    # Each request for a record, with the member it belongs to.
    records: tuple[tuple[Request, str], ...]
    admin: tuple[Request, ...]
    public: frozenset[str]


def read_plan(text: str) -> Plan:
    """Read a plan.

    Raises:
        PlanError: It can't be read, or a request goes somewhere else.
    """
    held = _read_parts(text)
    accounts, everyone, tables, records = (_part(held, name, dict) for name in NAMED)
    admin, public = (_part(held, name, list) for name in LISTED)
    _check_names(accounts, records, [*tables, *public])
    return Plan(
        accounts={name: _headers(each) for name, each in accounts.items()},
        everyone=_headers(everyone),
        tables={name: read_request(each) for name, each in tables.items()},
        records=tuple((read_request(each), owner) for each, owner in records.items()),
        admin=tuple(read_request(each) for each in admin),
        public=frozenset(public),
    )


def _read_parts(text: str) -> dict[str, Any]:
    """Return the parts of a plan for a copy that has nobody's real data."""
    try:
        held = json.loads(text)
    except ValueError as error:
        raise PlanError(NOT_JSON) from error
    if not isinstance(held, dict) or held.keys() - {*PARTS}:
        raise PlanError(ONLY)
    if held.get("data") != MADE_UP:
        raise PlanError(REAL_DATA)
    return held


def _check_names(
    accounts: dict[str, Any], records: dict[str, Any], tables: list[Any]
) -> None:
    """Refuse a plan that names somebody else, or something that's no table."""
    if accounts.keys() - {MEMBER, OTHER, ADMIN}:
        raise PlanError(f"The accounts are called {MEMBER}, {OTHER} and {ADMIN}.")
    if any(owner not in (MEMBER, OTHER) for owner in records.values()):
        raise PlanError(f"Each record belongs to {MEMBER} or {OTHER}.")
    if not all(isinstance(name, str) and TABLE.fullmatch(name) for name in tables):
        raise PlanError(NOT_A_TABLE)


def _part(held: dict[str, Any], name: str, shape: type) -> Any:
    """Return one part of the plan, which is empty when it's left out."""
    part = held.get(name, shape())
    if not isinstance(part, shape):
        kind = "names, each with its value" if shape is dict else "a list"
        raise PlanError(f"The {name} part has to be {kind}.")
    return part


def _headers(held: Any) -> dict[str, str]:
    """Return headers that can be sent, or say so without repeating them."""
    if not isinstance(held, dict) or not all(
        HEADER.fullmatch(name)
        and isinstance(value, str)
        and HEADER_VALUE.fullmatch(value)
        for name, value in held.items()
    ):
        raise PlanError(NOT_A_HEADER)
    return held


def read_request(words: Any) -> Request:
    """Read one request, which can't name an address of its own.

    Raises:
        PlanError: It isn't a method and a path.
    """
    match = REQUEST.fullmatch(words) if isinstance(words, str) else None
    if match is None:
        raise PlanError(ELSEWHERE)
    return Request(*match.groups())
