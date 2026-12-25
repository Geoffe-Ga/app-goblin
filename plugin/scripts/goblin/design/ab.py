"""Let the people who use a live app settle a design choice.

Half of them get today's version of one page and half get a new one, and the app
counts how many of each then do its main job. The person reads a page that says
so first, and nothing starts without their yes to it, or before the launch.

How many people it takes is worked out before the start. Stopping as soon as one
version is ahead would crown a winner by luck.
"""

import json
import math
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any

from goblin.approvals.store import check, fingerprint
from goblin.deploy.launch import LAUNCHED, STAGE
from goblin.deploy.record import read_live
from goblin.deploy.shared import find_in_package
from goblin.design.raw import LOOKS
from goblin.safety.secrets import git
from goblin.state.look import PLANNING_FOLDER

STEP = "side-by-side"
PAGE, STATE = "SIDE_BY_SIDE.md", "side-by-side.json"
TEMPLATES = Path(__file__).resolve().parents[3] / "templates" / "side_by_side"
CODE, ONLINE, TESTS = "side_by_side.py", "online.py", "tests/test_side_by_side.py"

NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
PATH = re.compile(r"/[A-Za-z0-9._~/-]{0,199}")
GOAL = re.compile(r"(GET|POST|PUT|PATCH|DELETE) (\S+)")
MOST_WORDS = 300
# A version that looks different says so with one of these.
REACTS = re.compile(r"data-side-by-side|sideBySide")
# What changes in online.py for a test: its import, its last value's name and its end.
STAGED, IMPORT = "\nfrom .stage import ", "\nfrom .side_by_side import SideBySide"
LAST, RENAMED = "\napp = ", "\nweb = "
AROUND = """
# A test with real people is running. App Goblin takes this out when it ends.
app = SideBySide(web, launched=is_launched())
"""
# How sure the count has to be: one false alarm in 20, and four real changes found
# in five.
ALARM, POWER = 1.959964, 0.841621
LONG = 12

WRONG_NAME = "Name the test with small letters, digits and dashes."
WRONG_PAGE = "Write the page like /prices, with nothing after a question mark."
WRONG_COUNTS = 'Write what counts like "POST /bookings".'
WRONG_SHARES = "Of 100 people, more have to do it with the new version than now."
WRONG_WEEK = "Leave the number of people a week out if nobody knows it."
NOT_LAUNCHED = (
    "The app isn't open to real people yet, so there's nobody to ask. Launch it first."
)
NO_PLAN = "There's no plan for a test. Make one first, with the plan command."
RUNNING = "The test {} is running. Stop it before you plan or start another."
NOT_RUNNING = "No test is running."
DAMAGED = f"{STATE} is damaged. Put back its last good version from git."
EDITED = f"{PAGE} doesn't say what the plan says. Make the plan again, and ask again."
NO_SECOND = (
    'Nothing in the app reacts to data-side-by-side="b" yet, so both versions would '
    "look the same. Build the second one first."
)
OTHER_ONLINE = (
    "online.py isn't the way App Goblin wrote it. Change it by hand: SideBySide has to "
    "go {}."
)
IN_THE_WAY = "{} is there already. Move it or give it another name first."
CHANGED = "{} was changed since the start, so it stays. Look at it, then remove it."

PAGE_TEXT = """\
# A test with real people: {name}

Nobody sees anything new before you say yes.

## What people get

- **Half of them:** {today}
- **The other half:** {new}
- **Where:** {address}{page}

## What gets counted

- **Seen:** how many people opened that page and got each version.
- **Done:** how many of them then {goal}. The app counts it when `{method} {path}` \
works.

That's four numbers, in the app's log on Railway. No names, no addresses, \
and nothing about one person.

So that people see the same version next time, their browser keeps a cookie for four \
weeks. It says which version they got and whether they were counted. Anyone whose \
browser asks not to be tracked gets today's version, no cookie, and isn't counted.

## How long it takes

It needs about {needed:,} people for each version, so {both:,} in all, and at least \
one whole week. That many can usually tell a real rise from {now:g} to {hoped:g} in \
100 from plain luck.{weeks}

Nobody picks a winner before then, because an early lead is mostly luck.

## Before you say yes

- **Your privacy page** should mention it: "We're comparing two versions of a page. \
A cookie remembers which one you got, and we count only totals."
- **The law:** in some places, like the EU and the UK, a cookie like this can need \
people's OK first. I'm no lawyer. If your app has users there, ask one.
- **You can stop any day.** Everyone then gets today's version again.
"""


class TrialError(Exception):
    """The test can't be planned, started or stopped. The message says why."""


@dataclass(frozen=True)
class Plan:
    """What a test shows, what it counts and how big a change would matter."""

    name: str
    page: str
    today: str
    new: str
    goal: str
    counts: str
    now: float
    hoped: float
    a_week: int | None = None

    def __post_init__(self) -> None:
        """Refuse what the app's code or the person's page can't hold.

        Raises:
            TrialError: One part can't be used.
        """
        if problems := [*self._find_problems()]:
            raise TrialError("\n".join(problems))

    def _find_problems(self) -> Iterator[str]:
        """Name every part that can't be used."""
        found = GOAL.fullmatch(self.counts)
        for holds, problem in (
            (NAME.fullmatch(self.name), WRONG_NAME),
            (PATH.fullmatch(self.page), WRONG_PAGE),
            (found and PATH.fullmatch(found[2]), WRONG_COUNTS),
            (0 < self.now < self.hoped < 100, WRONG_SHARES),
            (self.a_week is None or self.a_week > 0, WRONG_WEEK),
        ):
            if not holds:
                yield problem
        for words in (self.today, self.new, self.goal):
            if words != " ".join(words.split()) or not 0 < len(words) <= MOST_WORDS:
                yield f"Write this on one line, up to {MOST_WORDS} letters: {words!r}"

    @property
    def needed(self) -> int:
        """Return how many people each version needs."""
        return count_needed(self.now / 100, self.hoped / 100)

    @property
    def weeks(self) -> int | None:
        """Return how many whole weeks that takes, if anyone can tell."""
        return math.ceil(2 * self.needed / self.a_week) if self.a_week else None


@dataclass(frozen=True)
class Trial:
    """A plan, and when it ran.

    "files" holds a fingerprint of each file that the start added, and "runs" what
    each start of the server counted.
    """

    plan: Plan
    started: str | None = None
    stopped: str | None = None
    files: dict[str, str] = field(default_factory=dict)
    runs: dict[str, dict[str, int]] = field(default_factory=dict)

    @property
    def is_running(self) -> bool:
        """Say whether people are seeing two versions."""
        return self.started is not None and self.stopped is None


def count_needed(now: float, hoped: float) -> int:
    """Return how many people each version needs to tell two shares apart."""
    middle = (now + hoped) / 2
    apart = ALARM * math.sqrt(2 * middle * (1 - middle))
    apart += POWER * math.sqrt(now * (1 - now) + hoped * (1 - hoped))
    return math.ceil((apart / (hoped - now)) ** 2)


def write_plan(app: Path, plan: Plan) -> Path:
    """Write the page that the person says yes to.

    Raises:
        TrialError: The app hasn't launched, or a test is running.
        RecordError: What's known about the live app is damaged.
        OSError: A file can't be read or written.
    """
    _find_server(app)
    if (held := _read(app)) and held.is_running:
        raise TrialError(RUNNING.format(held.plan.name))
    page = app / PLANNING_FOLDER / PAGE
    page.write_text(_describe(app, plan), encoding="utf-8")
    save_trial(app, Trial(plan))
    return page


def start(app: Path, message: str, day: date) -> list[str]:
    """Put the test in the app, once the person's yes covers its page.

    Returns:
        The files that were written.

    Raises:
        ApprovalError: There's no yes to this page.
        TrialError: The app isn't ready for it.
        RecordError: What's known about the live app is damaged.
        GitError: Git can't list the app's files.
        OSError: A file can't be read or written.
    """
    home = _find_server(app)
    trial = read_trial(app)
    if trial.is_running:
        raise TrialError(RUNNING.format(trial.plan.name))
    check(app, STEP, message)
    page = (app / PLANNING_FOLDER / PAGE).read_text(encoding="utf-8")
    if page != _describe(app, trial.plan):
        raise TrialError(EDITED)
    if not _has_second_version(app):
        raise TrialError(NO_SECOND)
    online = _put_in((home / ONLINE).read_text(encoding="utf-8"))
    files = _render(home, trial.plan)
    if there := [str(path.relative_to(app)) for path in files if path.exists()]:
        raise TrialError(IN_THE_WAY.format(", ".join(there)))
    for path, text in (*files.items(), (home / ONLINE, online)):
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    added = {
        str(path.relative_to(app)): fingerprint(path.read_bytes()) for path in files
    }
    save_trial(app, Trial(trial.plan, started=day.isoformat(), files=added))
    return [*added, str((home / ONLINE).relative_to(app))]


def stop(app: Path, day: date) -> list[str]:
    """Take the test out again. Everyone then gets today's version.

    Returns:
        The files that were changed or removed.

    Raises:
        TrialError: No test is running, or someone changed its files.
        OSError: A file can't be read or written.
    """
    trial = read_trial(app)
    if not trial.is_running:
        raise TrialError(NOT_RUNNING)
    path = _find_package(app) / ONLINE
    online = _take_out(path.read_text(encoding="utf-8"))
    ours = {str(each.relative_to(app)) for each in _places(path.parent)}
    if not {*trial.files} <= ours:
        raise TrialError(DAMAGED)
    # By fingerprint, because a newer plugin may write these files another way.
    for name, was in trial.files.items():
        if (app / name).exists() and fingerprint((app / name).read_bytes()) != was:
            raise TrialError(CHANGED.format(name))
    path.write_text(online, encoding="utf-8")
    for name in trial.files:
        (app / name).unlink(missing_ok=True)
    save_trial(app, replace(trial, stopped=day.isoformat()))
    return [str(path.relative_to(app)), *trial.files]


def read_trial(app: Path) -> Trial:
    """Return the app's test.

    Raises:
        TrialError: There is none, or its file is damaged.
        OSError: The file can't be read.
    """
    if trial := _read(app):
        return trial
    raise TrialError(NO_PLAN)


def save_trial(app: Path, trial: Trial) -> None:
    """Keep a test in the app's planning folder.

    Raises:
        OSError: The file can't be written.
    """
    held = json.dumps(asdict(trial), indent=2, ensure_ascii=False) + "\n"
    (app / PLANNING_FOLDER / STATE).write_text(held, encoding="utf-8")


def _read(app: Path) -> Trial | None:
    """Return the test on record, if there is one."""
    path = app / PLANNING_FOLDER / STATE
    if not path.exists():
        return None
    try:
        held: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        parts: dict[str, Any] = held | {"plan": Plan(**held["plan"])}
        trial = Trial(**parts)
    except (ValueError, TypeError, KeyError, TrialError) as error:
        raise TrialError(DAMAGED) from error
    return trial


def _describe(app: Path, plan: Plan) -> str:
    """Return the page that says what a yes means."""
    method, _, path = plan.counts.partition(" ")
    weeks = ""
    if plan.weeks:
        weeks = f" With {plan.a_week:,} people a week, that's about {plan.weeks} weeks."
        if plan.weeks > LONG:
            weeks += (
                " That's long. Picking by eye, or testing a bolder change, would get "
                "you further."
            )
    return PAGE_TEXT.format(
        **asdict(plan),
        address=read_live(app).get("address", ""),
        method=method,
        path=path,
        needed=plan.needed,
        both=2 * plan.needed,
        weeks=weeks,
    )


def _find_server(app: Path) -> Path:
    """Return the folder of the app's server, once real people may come in."""
    home = _find_package(app)
    if not (home / LAUNCHED).is_file():
        raise TrialError(NOT_LAUNCHED)
    return home


def _find_package(app: Path) -> Path:
    """Return the folder that holds what runs online."""
    found = [path.parent for path in find_in_package(app, STAGE)]
    homes = [home for home in found if (home / ONLINE).is_file()]
    if len(homes) != 1:
        raise TrialError(NOT_LAUNCHED)
    return homes[0]


def _has_second_version(app: Path) -> bool:
    """Say whether anything in the app looks different for the second half."""
    listed = git(
        app,
        *("ls-files", "-z", "--cached", "--others", "--exclude-standard"),
        *("--", f":(exclude){PLANNING_FOLDER}", ":(exclude)*.py"),
    )
    paths = [app / name for name in listed.split("\0") if name]
    return any(
        REACTS.search(path.read_text(encoding="utf-8", errors="replace"))
        for path in paths
        if path.suffix in LOOKS and path.is_file()
    )


def _render(home: Path, plan: Plan) -> dict[Path, str]:
    """Return the files that a test adds to an app."""
    method, _, path = plan.counts.partition(" ")
    values = {
        "__TEST__": plan.name,
        "__PAGE__": plan.page,
        "__GOAL_METHOD__": method,
        "__GOAL_PATH__": path,
        "__PACKAGE__": home.name,
    }
    # One pass, so a value that looks like a blank is never filled in itself.
    blank = re.compile("|".join(values))
    return {
        place: blank.sub(
            lambda found: values[found[0]],
            (TEMPLATES / f"{place.name}.tmpl").read_text(encoding="utf-8"),
        )
        for place in _places(home)
    }


def _places(home: Path) -> tuple[Path, Path]:
    """Return where a test's code goes, and the tests of that code."""
    return home / CODE, home.parent / TESTS


def _put_in(text: str) -> str:
    """Return online.py with the test around the app."""
    once = all(text.count(part) == 1 for part in (STAGED, LAST))
    if not once or RENAMED in text or "is_launched()" not in text:
        raise TrialError(OTHER_ONLINE.format("around the app that it ends with"))
    return text.replace(STAGED, IMPORT + STAGED).replace(LAST, RENAMED) + AROUND


def _take_out(text: str) -> str:
    """Return online.py the way it was before the test."""
    ours = text.removesuffix(AROUND)
    once = all(ours.count(part) == 1 for part in (IMPORT + STAGED, RENAMED))
    if not once or ours == text:
        raise TrialError(OTHER_ONLINE.format("off the app again"))
    return ours.replace(IMPORT + STAGED, STAGED).replace(RENAMED, LAST)
