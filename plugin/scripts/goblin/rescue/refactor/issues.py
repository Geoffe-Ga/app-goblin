"""Write one issue of a clean-up, so that a thread with nothing else can build it."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from goblin.epic.data import KINDS, LONGEST_TITLE, REFACTOR
from goblin.gate.change import ChangedFile
from goblin.gate.risk import find_risks
from goblin.rescue.files import Place
from goblin.rescue.refactor.guards import Spot
from goblin.rescue.refactor.measure import EASY, OUTSIDE, Function
from goblin.rescue.repair.behavior import HOME
from goblin.rescue.repair.replay import RECORD

VISITS = str(HOME / RECORD)
ROLE = (
    "You're a senior engineer who cleans up code that people depend on, without "
    "changing what it does."
)

# The worst that could happen when code of this kind gets moved the wrong way.
WORST = dict(
    zip(
        KINDS,
        (
            "someone can't sign in, or gets in who shouldn't",
            "someone sees or changes what only others may",
            "someone pays the wrong amount",
            "someone sees what belongs to another person",
            "something is deleted that should have stayed",
            "something is saved wrong, or not at all",
            "a key ends up where others can read it",
            "code that other people wrote gets into the app",
        ),
        strict=True,
    )
)
UNDO = "yes, by going back to the version before it."
STAYS = (
    "the code goes back to the version before it, and what happened until then stays."
)
CAN_BE_UNDONE = frozenset({"sign-in", "new packages"})

NEW_TOOL = {
    "kinds": ["new packages"],
    "change": "May add a tool that runs tests while the app is built. Visitors never "
    "get it.",
    "worst": "code that other people wrote reads the app's code.",
    "undo": UNDO,
}

FORMAT = """\
- One small pull request that closes this issue
- A description that says what's easier to follow now, and how to undo it"""
TEST_FORMAT = """\
- One small pull request that closes this issue, with tests in it and no other change
- A description that says what's watched now that wasn't before"""
HOW = """\
Take out one part at a time, and give it a name that says what it does: a function for \
each kind of request, an early answer in place of a deep `else`, a table in place of a \
long row of `if`. Make no part that only moves the tangle somewhere else."""
LIMITS = f"""\
- Nothing in `{VISITS}` is changed or taken out, and neither is any other test. New \
ones may be added. If one has to change, this waits for the person.
- Before you move a part that no visit goes through, add one that does.
- If you find a bug, file an issue for it and leave it as it is. Somebody may count on \
what the app does today."""
TEST_LIMITS = f"""\
- The app's own code stays as it is.
- A hole is never written down as right. If the function lets the wrong people in, \
stop and tell the person.
- Nothing in `{VISITS}` is changed or taken out."""

TRIED = f"""\
A copy of the app had it broken on purpose, and no visit in `{VISITS}` pointed at it: \
each one went as before, or the copy didn't even start."""
NOT_TRIED = f"""\
Nothing here could break it on purpose, so nobody knows whether a visit in `{VISITS}` \
goes through it. Break it by hand first, and make the visits. If one fails already, \
say which one, and this issue is done."""
FAILS = """\
Put an error in the first line of the function, and the new test fails. Take it out \
again, and it passes."""
OUTSIDE_FAILS = """\
Change what one part of that code does, and the new test fails. Change it back, and it \
passes."""


@dataclass(frozen=True)
class Step:
    """One step that a function takes, and how many ways are left after it."""

    spot: Spot
    target: int
    number: int
    of: int


def write_test(name: str, spot: Spot, was_tried: bool) -> dict[str, Any]:
    """Return the issue that has a function watched before it's touched.

    Args:
        name: The issue's ID.
        spot: The function.
        was_tried: Whether a copy of the app had it broken on purpose.
    """
    function, path = spot.function, _quote(spot.path)
    return {
        "id": name,
        "title": _title(f"test: notice when {function.name} breaks", spot),
        "plain": f"Adds a check for the part called “{function.name}”, which nothing "
        "watches today. Nothing changes for visitors.",
        "risks": [],
        "after": [],
        "builds": [REFACTOR + spot.path],
        "files": [spot.path, VISITS],
        "role": ROLE,
        "goal": f"A test fails when {_call(function)} in {path} breaks.",
        "context": f"It starts at line {function.line} and has {function.ways} ways "
        f"through it. {TRIED if was_tried else NOT_TRIED}\n\nIf a request can reach "
        "it, add a visit there, with the `rescue-repair` skill. If it only runs on the "
        "page or on a phone, write a test with the tool that the app has for that. "
        "Cover what people do with it most, and what it says when something is wrong.",
        "format": TEST_FORMAT,
        "examples": OUTSIDE_FAILS if function.name == OUTSIDE else FAILS,
        "limits": TEST_LIMITS,
    }


def write_step(name: str, step: Step, guards: list[str], text: str) -> dict[str, Any]:
    """Return the issue that takes a function one step further."""
    spot, function = step.spot, step.spot.function
    steps = f", step {step.number} of {step.of}" if step.of > 1 else ""
    now = "" if step.number == 1 else ", before the first step"
    lines = text.splitlines()[function.line - 1 : function.end]
    return {
        "id": name,
        "title": _title(f"refactor: untangle {function.name}{steps}", spot),
        "plain": f"Makes the part called “{function.name}” easier to change{steps}. "
        "Nothing changes for visitors.",
        "risks": list(_find_risks(spot.path, lines)),
        "builds": [REFACTOR + spot.path],
        "files": [spot.path, VISITS],
        "role": ROLE,
        "goal": f"At most {step.target} ways lead through {_call(function)} in "
        f"{_quote(spot.path)}, and through every function that was taken out of it. "
        "The app does what it did.",
        "context": f"It has {function.ways} ways through it{now}, and up to {EASY} is "
        f"easy to follow. It starts at line {function.line}, unless something above it "
        f"has changed since.\n\n{_say_guards(guards)}\n\n{HOW}",
        "format": FORMAT,
        "examples": f"`rescue_refactor.py rank` counts {step.target} or less for "
        f"{_call(function)}, and `rescue_refactor.py check` says that the app does "
        "what it did before, with every test still there.",
        "limits": LIMITS,
    }


def _say_guards(guards: list[str]) -> str:
    """Name the visits that protect a function, or say where its test comes from."""
    if not guards:
        return "The issue before this one adds the test that protects it."
    # The visits are the app's own words, so they stay in a block of plain text.
    visits = "\n".join(str(Place(guard)) for guard in guards)
    return (
        f"These visits in `{VISITS}` go through it, and they fail when it breaks:\n\n"
        f"~~~text\n{visits}\n~~~"
    )


def _find_risks(path: str, lines: list[str]) -> Iterator[dict[str, Any]]:
    """Say what a mistake here could do, in the kinds that the merge gate goes by."""
    patch = "\n".join(f"+{line}" for line in lines)
    file = ChangedFile((path,), patch, is_clear=True)
    found = {risk.kind for risk in find_risks([file])}
    kinds = [kind for kind in KINDS if kind in found]
    if kinds:
        yield {
            "kinds": kinds,
            "change": f"Moves code that has to do with {_list(kinds)}, and shouldn't "
            "change what it does.",
            "worst": f"{'; '.join(WORST[kind] for kind in kinds)}.",
            "undo": UNDO if {*kinds} <= CAN_BE_UNDONE else STAYS,
        }


def _title(words: str, spot: Spot) -> str:
    """Name the file too, if there's room for it."""
    whole = f"{words} in {PurePosixPath(spot.path).name}"
    return whole if len(whole) <= LONGEST_TITLE else words[:LONGEST_TITLE]


def _call(function: Function) -> str:
    """Write a function's name as code, if it has one."""
    return function.name if " " in function.name else _quote(function.name)


def _quote(name: str) -> str:
    """Write a name as code, which is how an issue names a file."""
    return f"`{name}`"


def _list(names: list[str]) -> str:
    """Write a list the way a person would."""
    *most, last = names
    return f"{', '.join(most)} and {last}" if most else last
