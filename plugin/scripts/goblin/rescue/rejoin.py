"""Bring a rescued app onto the main path, where new features get planned.

A new app gets there through an idea and an interview. This one is there already, so
what it does today stands in for the answers, and the next step is the decision sheet.
"""

from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any

from goblin.epic.data import epic_path, read_epics
from goblin.interview.answers import Answer, close, play_back
from goblin.interview.sources import Source
from goblin.rescue.files import read_app
from goblin.rescue.parts import Map, draw_map
from goblin.rescue.repair import ledger
from goblin.rescue.repair.behavior import HOME, read_record
from goblin.rescue.repair.closing import CLOSED, UNDER_WAY
from goblin.rescue.repair.keys import KEY_KINDS, RETIRE
from goblin.state.github_state import is_clean_up
from goblin.state.look import ANSWERS

TODAY = (Source("the app as it is today", ""),)

NOT_YET = "New features wait, because the rescue isn't finished:"
NOBODY_AGREED = "Nobody said yet which leaks the yes covers"
OPEN_LEAK = "Number {} on the list of leaks is still open"
NOT_FILED = (
    "The clean-up in docs/goblin/epic.json isn't on GitHub. File it, or take it out of "
    "there if the person doesn't want it"
)
OPEN_ISSUE = "Issue #{} of the clean-up is still open"
ON_THE_PATH = "This app is on the main path already. The start skill says what's next."


class NotFinishedError(Exception):
    """The rescue isn't finished, or it has been for a while. The message says so."""


def refuse_unfinished(app: Path, folder: Path, work: Iterable[Any]) -> None:
    """Stop while something that the person agreed to is still to be done.

    Args:
        app: A clone of the app's repo.
        folder: Where the app's plan waited during the rescue.
        work: The issues in the app's repo that somebody there agreed to.

    Raises:
        NotFinishedError: Something is, and the message names all of it.
        LedgerError: The notes about the leaks are damaged.
        SpecError: The plan in the repo isn't whole.
        OSError: A file can't be read.
    """
    open_ones = [*_find_open_leaks(folder), *_find_open_issues(app, work)]
    if open_ones:
        raise NotFinishedError("\n- ".join([NOT_YET, *open_ones]))


def _find_open_leaks(folder: Path) -> Iterator[str]:
    """Name each leak that the yes covers and nobody has closed."""
    leaks = ledger.read_leaks(folder)
    if not leaks:
        return
    held, repairs = ledger.read(folder), ledger.read_repairs(folder)
    if ledger.LEFT_OUT not in held:
        yield NOBODY_AGREED
        return
    for number, leak in enumerate(leaks, 1):
        repair = repairs.get(str(number), {})
        is_key = leak.kind in KEY_KINDS
        # Tidying the history comes after that, and nobody has to do it.
        done = RETIRE in repair.get(ledger.DONE, []) if is_key else CLOSED in repair
        is_begun = held.get(UNDER_WAY) == number
        if number not in held[ledger.LEFT_OUT] and (is_begun or not done):
            yield OPEN_LEAK.format(number)


def _find_open_issues(app: Path, work: Iterable[Any]) -> Iterator[str]:
    """Name what's left of the clean-up, if one was planned."""
    if not epic_path(app).is_file():
        return
    if not any(epic.is_refactor for epic in read_epics(app)):
        return
    filed = [issue for issue in work if is_clean_up(issue)]
    if not filed:
        yield NOT_FILED
    for issue in filed:
        if issue["state"] == "open":
            yield OPEN_ISSUE.format(issue["number"])


def join(app: Path, idea: str) -> tuple[str, str]:
    """Add what the app does today to the person's words, as settled answers.

    Args:
        app: A clone of the app's repo.
        idea: What IDEA.md holds.

    Returns:
        The whole idea file, and the lines to show the person.

    Raises:
        NotFinishedError: The answers are there already.
        BehaviorError: Files of the app's own are where the visits go.
        OSError: A file can't be read.
    """
    if ANSWERS.search(idea):
        raise NotFinishedError(ON_THE_PATH)
    found, record = draw_map(read_app(app)), read_record(app)
    waiting, lines = play_back(idea, _list_answers(found, record))
    return close(waiting), lines


def _list_answers(found: Map, record: Mapping[str, Any]) -> Iterator[Answer]:
    """Answer the interview's questions with the app itself.

    What the code shows is a fact. What the person wants with it is a guess, and
    they'll see it marked as one.
    """
    visits = record.get("visits", [])
    people = _list(dict.fromkeys(visit["who"] for visit in visits))
    seen = f" The {len(visits)} visits in {HOME} say what that is." if visits else ""
    yield _guess("Who it's for", f"Everyone it serves today{_after(people)}.")
    yield _guess("What it must do first", f"Keep doing what it does today.{seen}")
    yield _guess(
        "What it must never do",
        "Stop doing something that people use, unless that was chosen.",
    )
    tables = _list(sorted(found.tables))
    yield _fact("What it remembers", tables, "Nothing in a table that its code sets up")
    yield _fact("Where it runs", _list(found.sites), "Its code names no address")
    yield _guess(
        "What done looks like",
        "The new features work, and everything from before still does.",
    )
    yield _fact(
        "What it's built with",
        _list([*_list_languages(found), *found.services]),
        "Its code lists no package and no outside service",
    )


def _list_languages(found: Map) -> Iterator[str]:
    """Say which languages the app takes its packages from."""
    names = {"npm": "JavaScript", "pypi": "Python"}
    for registry, packages in found.packages.items():
        if packages:
            yield f"{names[registry]} packages"


def _guess(topic: str, text: str) -> Answer:
    """Return an answer that nobody gave."""
    return Answer(topic, text, guess=True)


def _fact(topic: str, text: str, nothing: str) -> Answer:
    """Return an answer that the app's own code gives."""
    return Answer(topic, f"{text or nothing}.", guess=False, sources=TODAY)


def _after(names: str) -> str:
    """Put a list after a colon, if there's anything in it."""
    return f": {names}" if names else ""


def _list(names: Iterable[str]) -> str:
    """Write a list the way a person would."""
    *most, last = ["", *names]
    first = ", ".join(filter(None, most))
    return f"{first} and {last}" if first else last
