"""Write down what an app does today, so that a repair can't break it unseen.

It starts a copy of the app, visits it as made-up people, and keeps what each one
got. Two fresh copies are compared, so that what's different each time, like the
time of day, isn't taken for a change.

A hole is never written down as right. What the wrong people can open goes into a
list of holes, which stays out of the app and its repo.
"""

import json
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import Any

from goblin.rescue.checks.access import ANYONE, Copy, check_access
from goblin.rescue.checks.keys import MADE_PUBLIC
from goblin.rescue.checks.plan import (
    ADMIN,
    MEMBER,
    OTHER,
    Plan,
    PlanError,
    Request,
    read_plan,
    read_request,
)
from goblin.rescue.checks.result import Result
from goblin.rescue.files import App, Place, read_app
from goblin.rescue.key_names import SETTING, SETTINGS, find_keys
from goblin.rescue.repair import replay
from goblin.rescue.repair.replay import (
    CHANGES,
    NOTHING,
    RECORD,
    STRANGER,
    Answer,
    Start,
    ask,
    find_changes,
    gets_nothing,
    headers_of,
    run_copy,
    went_well,
)
from goblin.state.look import PLANNING_FOLDER

HOME = PurePosixPath("tests/behavior")
CHECK = "check_behavior.py"
HOLES = "holes.json"
PEOPLE = (STRANGER, MEMBER, OTHER, ADMIN)
# A file that only shows which settings there are has no real value in it.
EXAMPLES = (".example", ".sample", ".template")
SHORTEST_KEY = 6

NO_START = (
    'Say how to start the copy, like "start": {"run": ["npm", "start"], "settings": '
    '{"PORT": "{port}"}}. The command is a list of words, and each setting is text.'
)
NOT_VISITS = 'Each visit is one person and one request, like {"a member": "GET /me"}.'
NOBODY = "There's nothing to write down. Add what people do in the app under visits."
REAL_SETTINGS = (
    "{} would reach the copy from {}. Give each one a made-up value in the plan's "
    "settings, so that the copy can't open anything real."
)
REAL_KEY = (
    "What would be written down holds a key from the app's code. This goes into the "
    "app's repo, so use made-up values only."
)
IN_THE_WAY = "{} is there already, and App Goblin didn't write it. Move it first."
CHANGED = "The app does something else than before, so nothing was written:"
VANISHED = (
    "These would no longer be checked, so nothing was written. Add them to visits, or "
    "take them out of behavior.json if the person says that they should go:"
)
IS_A_HOLE = "{} is a hole, so it can't be written down as right. Take it out of visits."
DOESNT_WORK = (
    "{} doesn't work today, so it can't be written down as right. Check how it's "
    "asked, or take it out of visits."
)
NOT_WRITTEN = "{} gave no clear answer, so it isn't written down."
NOT_FRESH = (
    "{} came out differently on a fresh copy. The command has to make the tables and "
    "the made-up people anew each time it starts."
)
WHO_NEEDS_IT = (
    "Nobody is written down as someone who may use {}, because it's open to people "
    "who shouldn't. Ask who needs it, and add them to visits."
)
NOTHING_YET = "Nothing was written down yet. Run record first."


class BehaviorError(ValueError):
    """Nothing was written down. The message says why."""


@dataclass(frozen=True)
class Visit:
    """One person who asks the app for one thing."""

    who: str
    request: Request

    @property
    def asks(self) -> str:
        """Return the whole request, its body too."""
        body = f" {self.request.body}" if self.request.body else ""
        return f"{self.request.method} {self.request.path}{body}"

    def __str__(self) -> str:
        """Return the visit on one line, with no key and no body."""
        return f"{self.who}: {self.request}"


@dataclass(frozen=True)
class Door:
    """One request on the plan, who tries it, and the plan for it alone."""

    request: Request
    people: tuple[str, ...]
    plan: Plan
    # Who it's for. A table can be for anyone, so nobody is named.
    owners: tuple[str, ...] = ()


@dataclass
class Found:
    """What a look at the app's doors turned up."""

    right: list[Visit] = field(default_factory=list)
    # What the wrong people can open today, and what the audit says about it.
    holes: dict[Visit, str] = field(default_factory=dict)
    unsure: list[str] = field(default_factory=list)


def record(app: Path, text: str) -> Found:
    """Write what the app does today into its tests, and return what isn't in there.

    Args:
        app: The app's code.
        text: The audit's plan, with how to start a copy and what people do.

    Raises:
        BehaviorError: Something is in the way. Nothing was written.
        CopyError: A copy of the app didn't start.
        PlanError: The plan can't be read.
        OSError: A file can't be read or written.
    """
    plan = read_plan(text)
    start, wanted = _read_start(json.loads(text)), _read_visits(json.loads(text), plan)
    code = read_app(app)
    _refuse_real_settings(code, start)
    old = read_record(app)
    if old and (changes := _repeat(app, code, old)):
        raise BehaviorError("\n- ".join([CHANGED, *changes]))
    new: dict[str, Any] = {
        "start": asdict(start),
        "accounts": plan.accounts,
        "everyone": plan.everyone,
    }
    _refuse_real_keys(code, new)
    found = _look(app, start, plan, wanted)
    new["visits"] = _write_visits(app, start, wanted, found, new)
    _keep_old(old, new)
    _refuse_real_keys(code, new)
    if changes := list(find_changes(app, new)):
        raise BehaviorError(NOT_FRESH.format(changes[0]))
    write_record(app, new)
    return found


def check(app: Path) -> list[str]:
    """Name what the app does differently from what was written down.

    Raises:
        BehaviorError: Nothing was written down yet, or real settings are in reach.
        CopyError: The copy didn't start, or the record is damaged.
    """
    old = read_record(app)
    if not old:
        raise BehaviorError(NOTHING_YET)
    return _repeat(app, read_app(app), old)


def save_holes(folder: Path, found: Found) -> None:
    """Write what's open today into the waiting folder, and never into the app."""
    home = folder / PLANNING_FOLDER
    home.mkdir(parents=True, exist_ok=True)
    holes = [
        {"who": hole.who, "request": str(hole.request), "what": what}
        for hole, what in found.holes.items()
    ]
    (home / HOLES).write_text(json.dumps(holes, indent=2) + "\n", encoding="utf-8")


def try_doors(app: Path, text: str) -> Result:
    """Try everything on the plan again, on a fresh copy of the app as it is now.

    Raises:
        BehaviorError: The copy would open something real.
        CopyError: The copy didn't start.
        PlanError: The plan can't be read.
        OSError: A file can't be read.
    """
    plan, start = read_plan(text), _read_start(json.loads(text))
    _refuse_real_settings(read_app(app), start)
    with run_copy(app, start) as port:
        return check_access(Copy(f"http://localhost:{port}", plan), plan, {})


def _repeat(app: Path, code: App, old: Mapping[str, Any]) -> list[str]:
    """Repeat the visits from before, unless the copy would open something real."""
    _refuse_real_settings(code, _read_start(old))
    return list(find_changes(app, old))


def _read_start(held: Mapping[str, Any]) -> Start:
    """Read how to start a copy of the app."""
    start = held.get("start")
    if not isinstance(start, dict) or start.keys() - {"run", "settings", "port"}:
        raise PlanError(NO_START)
    run, settings, port = start.get("run"), start.get("settings", {}), start.get("port")
    if (
        not (isinstance(run, list) and run and isinstance(settings, dict))
        or not all(isinstance(each, str) for each in (*run, *settings.values()))
        or not isinstance(port, int | None)
    ):
        raise PlanError(NO_START)
    return Start(tuple(run), settings, port)


def _read_visits(held: Mapping[str, Any], plan: Plan) -> list[Visit]:
    """Read what people do in the app, in the order that they do it."""
    visits = held.get("visits", [])
    if not isinstance(visits, list) or not all(
        isinstance(each, dict) and len(each) == 1 for each in visits
    ):
        raise PlanError(NOT_VISITS)
    pairs = [pair for each in visits for pair in each.items()]
    if any(who not in {STRANGER, *plan.accounts} for who, _ in pairs):
        raise PlanError(NOT_VISITS)
    return [Visit(who, read_request(words)) for who, words in pairs]


def _refuse_real_settings(code: App, start: Start) -> None:
    """Stop before a copy starts with the app's own settings."""
    for path, text in code.texts.items():
        name = PurePosixPath(path).name
        if SETTINGS.fullmatch(name) and not name.endswith(EXAMPLES):
            named = {
                found[1] for found in map(SETTING.match, text.splitlines()) if found
            }
            if real := sorted(named - start.settings.keys()):
                raise BehaviorError(REAL_SETTINGS.format(", ".join(real), Place(path)))


def _refuse_real_keys(code: App, held: Mapping[str, Any]) -> None:
    """Stop when something from the app's own code would open something."""
    text = json.dumps(held, ensure_ascii=False)
    for key in find_keys(code):
        value = key.value.strip().strip("\"'")
        private = len(value) >= SHORTEST_KEY and not MADE_PUBLIC.fullmatch(value)
        if private and value in text:
            raise BehaviorError(REAL_KEY)


def _look(app: Path, start: Start, plan: Plan, wanted: Iterable[Visit]) -> Found:
    """Try every door on the plan, and tell what's right from what's a hole."""
    found = Found()
    with run_copy(app, start) as port:
        copy = Copy(f"http://localhost:{port}", plan)
        for visit in wanted:
            copy.ask(visit.request, visit.who)
        for door in _list_doors(plan):
            _try_door(copy, door, found)
    named = {visit.request for visit in (*wanted, *found.right)}
    asked = {visit.request: None for visit in found.holes if visit.request not in named}
    found.unsure += [WHO_NEEDS_IT.format(request) for request in asked]
    # An admin acts before the others try to, so an open door can't change the answer.
    acts = {*plan.admin}
    found.right.sort(key=lambda visit: (visit.request in acts, visit.who != ADMIN))
    return found


def _list_doors(plan: Plan) -> Iterator[Door]:
    """Return each request on the plan with the people who try it."""
    alone = replace(plan, tables={}, records=(), admin=())
    for table, request in plan.tables.items():
        yield Door(request, PEOPLE, replace(alone, tables={table: request}))
    for request, owner in plan.records:
        only = replace(alone, records=((request, owner),))
        yield Door(request, (STRANGER, MEMBER, OTHER), only, (owner,))
    for request in plan.admin:
        only = replace(alone, admin=(request,))
        yield Door(request, (STRANGER, MEMBER, ADMIN), only, (ADMIN,))


def _try_door(copy: Copy, door: Door, found: Found) -> None:
    """Try one door, and sort its visitors by whether they belong there."""
    result = check_access(copy, door.plan, {})
    found.unsure += result.unsure
    right = [*door.people] if result.fine else []
    for leak in result.leaks:
        wrong = _name_outsiders(door, anyone=leak.what.startswith(ANYONE))
        right = [*door.owners, *(() if STRANGER in wrong else (STRANGER,))]
        found.holes |= {Visit(who, door.request): leak.what for who in wrong}
    known = {STRANGER, *door.plan.accounts}
    found.right += [Visit(who, door.request) for who in right if who in known]


def _name_outsiders(door: Door, *, anyone: bool) -> list[str]:
    """Name the people who get through an open door and shouldn't."""
    if anyone and not door.owners:
        # While strangers get in, nobody can tell what members should see.
        return [STRANGER]
    members = [who for who in (MEMBER, OTHER) if who in door.people]
    outsiders = [who for who in members if who not in door.owners]
    return [STRANGER, *outsiders] if anyone else outsiders


def _write_visits(
    app: Path, start: Start, wanted: list[Visit], found: Found, new: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Make every visit that's right on two fresh copies, and keep the answers."""
    if hole := next((visit for visit in wanted if visit in found.holes), None):
        raise BehaviorError(IS_A_HOLE.format(hole))
    others = [visit for visit in dict.fromkeys(found.right) if visit not in wanted]
    if not (visits := [*wanted, *others]):
        raise BehaviorError(NOBODY)
    first, second = (list(_make_visits(app, start, visits, new)) for _ in range(2))
    written = []
    for visit, one, two in zip(visits, first, second, strict=True):
        if gets := _judge(visit, one, two, wanted=visit in wanted):
            written.append({"who": visit.who, "request": visit.asks, "gets": gets})
        else:
            found.unsure.append(NOT_WRITTEN.format(visit))
    return written


def _judge(visit: Visit, one: Answer, two: Answer, *, wanted: bool) -> Any:
    """Return what someone gets, or nothing at all when that isn't clear."""
    if not wanted and gets_nothing(visit.asks, one):
        return NOTHING
    if went_well(one):
        return asdict(one) | {"data": _settle(visit, one.data, two.data)}
    if wanted:
        raise BehaviorError(DOESNT_WORK.format(visit))
    return None


def _make_visits(
    app: Path, start: Start, visits: Iterable[Visit], people: Mapping[str, Any]
) -> Iterator[Answer]:
    """Make each visit on a fresh copy, and return what came back."""
    with run_copy(app, start) as port:
        for visit in visits:
            yield ask(port, visit.asks, headers_of(people, visit.who))


def _settle(visit: Visit, one: Any, two: Any) -> Any:
    """Keep what two fresh copies agree on, and mark what's different each time."""
    if _shape(one) != _shape(two):
        raise BehaviorError(NOT_FRESH.format(visit))
    if isinstance(one, dict):
        return {name: _settle(visit, one[name], two[name]) for name in one}
    if isinstance(one, list):
        return [_settle(visit, *pair) for pair in zip(one, two, strict=True)]
    return one if one == two else CHANGES


def _shape(data: Any) -> Any:
    """Say what an answer is made of, apart from what it says."""
    if isinstance(data, list):
        return len(data)
    return {*data} if isinstance(data, dict) else None


def _keep_old(old: Mapping[str, Any], new: dict[str, Any]) -> None:
    """Keep every answer from before, and stop if a visit would get lost."""
    before = _by_turn(old.get("visits", []))
    now = _by_turn(new["visits"])
    if lost := [f"{who}: {request}" for who, request, _ in before.keys() - now.keys()]:
        raise BehaviorError("\n- ".join([VANISHED, *sorted(lost)]))
    for turn, visit in before.items():
        now[turn]["gets"] = visit["gets"]


def _by_turn(
    visits: Iterable[dict[str, Any]],
) -> dict[tuple[str, str, int], dict[str, Any]]:
    """Name each visit, and count the ones that someone makes more than once."""
    turns: Counter[tuple[str, str]] = Counter()
    named = {}
    for visit in visits:
        who, request = visit["who"], visit["request"]
        turns[who, request] += 1
        named[who, request, turns[who, request]] = visit
    return named


def read_record(app: Path) -> dict[str, Any]:
    """Return what was written down before, or nothing.

    Raises:
        BehaviorError: Files of the app's own are in that place.
    """
    folder = app / HOME
    for name in (RECORD, CHECK):
        # Writing to a link would write wherever it leads.
        if (folder / name).is_symlink():
            raise BehaviorError(IN_THE_WAY.format(HOME / name))
    there = [folder / name for name in (RECORD, CHECK) if (folder / name).exists()]
    if not there:
        return {}
    try:
        old = json.loads((folder / RECORD).read_bytes())
        _read_start(old)
        _by_turn(old["visits"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        path = there[0].relative_to(app).as_posix()
        raise BehaviorError(IN_THE_WAY.format(path)) from error
    return dict(old)


def write_record(app: Path, new: Mapping[str, Any]) -> None:
    """Write the visits, and the script that repeats them, into the app's tests.

    Raises:
        BehaviorError: Something else is in that place.
        OSError: It can't be written.
    """
    folder = app / HOME
    if not folder.resolve().is_relative_to(app.resolve()):
        raise BehaviorError(IN_THE_WAY.format(HOME))
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(new, indent=2, ensure_ascii=False)
    (folder / RECORD).write_text(f"{text}\n", encoding="utf-8")
    (folder / CHECK).write_bytes(Path(replay.__file__).read_bytes())
