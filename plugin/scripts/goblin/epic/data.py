"""Read the plan's epics from data: each issue, in order, and its six parts."""

import json
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.spec.data import SpecError, spec_path
from goblin.spec.words import check_lines, check_parts, has_words, one_line, part_of

# A thread that never saw the chat reads an issue cold, so each one has all six.
PARTS = ("role", "goal", "context", "format", "examples", "limits")
LISTS = ("builds", "after", "files", "makes")
RISK = ("change", "worst", "undo")
# What the person has to know about before they say yes, in the spec's words.
KINDS = (
    "sign-in",
    "permissions",
    "payments",
    "personal data",
    "deleting data",
    "database changes",
    "secrets",
    "new packages",
)
EPIC_ID = re.compile(r"E[1-9][0-9]*")
ISSUE_ID = re.compile(r"(E[1-9][0-9]*)\.[1-9][0-9]*")
LONGEST_TITLE = 100
# In front of a part of the look, which comes from DESIGN.md and not the scope.
DESIGN = "design:"
# In front of a file that gets cleaned up. That adds nothing to the app, so it's in no
# scope. rescue_refactor.py writes these.
REFACTOR = "refactor:"


@dataclass(frozen=True)
class Risk:
    """One risky change: what it does to the app, and how bad it could get."""

    kinds: tuple[str, ...]
    change: str
    worst: str
    undo: str


@dataclass(frozen=True)
class Issue:
    """One small pull request's worth of work.

    It builds features from the scope or picks from the design, waits for earlier
    issues, reads or changes files that are there by then, and makes new ones. The
    person reads what it does in plain words, and each risky change in it, before
    anything gets built.
    """

    id: str
    title: str
    plain: str
    risks: tuple[Risk, ...]
    builds: tuple[str, ...]
    waits_for: tuple[str, ...]
    files: tuple[str, ...]
    makes: tuple[str, ...]
    parts: dict[str, str]

    @property
    def features(self) -> tuple[str, ...]:
        """Return the features it builds, by their IDs in the scope."""
        others = (DESIGN, REFACTOR)
        return tuple(name for name in self.builds if not name.startswith(others))

    @property
    def looks(self) -> tuple[str, ...]:
        """Return the parts of the look it builds, by their short names."""
        return tuple(
            name.removeprefix(DESIGN) for name in self.builds if name.startswith(DESIGN)
        )

    @property
    def is_refactor(self) -> bool:
        """Say whether it only cleans up code that's there, and builds nothing."""
        return all(name.startswith(REFACTOR) for name in self.builds)


@dataclass(frozen=True)
class Epic:
    """Issues that make one thing work together, in the order to build them."""

    id: str
    title: str
    outcome: str
    issues: tuple[Issue, ...]

    @property
    def is_refactor(self) -> bool:
        """Say whether it only cleans up code that's there."""
        return all(issue.is_refactor for issue in self.issues)


def epic_path(app: Path) -> Path:
    """Return where an app keeps its epics as data."""
    return spec_path(app).with_name("epic.json")


def read_epics(app: Path) -> tuple[Epic, ...]:
    """Return the plan's epics, in order.

    Raises:
        SpecError: They aren't there or aren't whole. It lists every problem.
        OSError: They can't be read.
    """
    path = epic_path(app)
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise SpecError(f"There's no {path}. Write the epic's data first.") from error
    except ValueError as error:
        raise SpecError(f"{path} can't be read: {error}") from error
    refuse(app, list(_check(held)))
    return _build(held["epics"])


def count(number: int, what: str) -> str:
    """Say how many epics or issues there are."""
    return f"{number} {what}" if number == 1 else f"{number} {what}s"


def refuse(app: Path, problems: list[str]) -> None:
    """Stop when there's a problem, and name them all at once."""
    if problems:
        lines = "\n".join(f"- {problem}" for problem in problems)
        raise SpecError(f"Fix this in {epic_path(app)} first:\n{lines}")


def _build(held: list[dict[str, Any]]) -> tuple[Epic, ...]:
    """Turn data that was checked into epics."""
    first = _find_first(held)
    return tuple(
        Epic(
            id=epic["id"],
            title=one_line(epic["title"]),
            outcome=one_line(epic["outcome"]),
            issues=tuple(
                _build_issue(issue, (first, epic["issues"][0]["id"]))
                for issue in epic["issues"]
            ),
        )
        for epic in held
    )


def _find_first(held: list[dict[str, Any]]) -> str:
    """Return the first issue that builds something, or else the very first."""
    issues = [issue for epic in held for issue in epic["issues"]]
    building = (each["id"] for each in issues if not _is_refactor(each))
    return str(next(building, issues[0]["id"]))


def _is_refactor(held: dict[str, Any]) -> bool:
    """Say the same about an issue's data as Issue.is_refactor."""
    return all(name.startswith(REFACTOR) for name in held["builds"])


def _build_issue(held: dict[str, Any], openers: tuple[str, str]) -> Issue:
    """Turn one issue's data into an issue.

    Args:
        held: The data.
        openers: The first issue of the whole plan, and the first of this epic. Each
            is a skeleton that the later ones fill in, so those wait for it. Cleaning
            up needs none, so one that gets stuck doesn't hold up the others.
    """
    first, opener = openers
    waits_for = held.get("after", [])
    if not _is_refactor(held):
        waits_for = [first if held["id"] == opener else opener, *waits_for]
    lists = {name: tuple(held.get(name, ())) for name in ("files", "makes")}
    return Issue(
        id=held["id"],
        title=one_line(held["title"]),
        plain=one_line(held["plain"]),
        risks=tuple(map(_build_risk, held["risks"])),
        builds=tuple(held["builds"]),
        waits_for=tuple(
            each for each in dict.fromkeys(waits_for) if each != held["id"]
        ),
        parts={part: held[part].strip() for part in PARTS},
        **lists,
    )


def _build_risk(held: dict[str, Any]) -> Risk:
    """Turn data about one risky change into a risk."""
    words = {part: one_line(held[part]) for part in RISK}
    return Risk(kinds=tuple(dict.fromkeys(held["kinds"])), **words)


def _check(held: Any) -> Iterator[str]:
    """Say everything that's wrong with the data's shape."""
    yield from check_parts(held, "The file", others=("epics",))
    epics = part_of(held, "epics")
    if not isinstance(epics, list) or not epics:
        yield "The file needs a list of epics."
        return
    names: list[str] = []
    for number, epic in enumerate(epics, 1):
        where = _name_of(epic, f"Epic {number}")
        yield from _check_epic(epic, where)
        names.append(where)
        for place, issue in enumerate(_issues_of(epic), 1):
            spot = _name_of(issue, f"{where}, issue {place}")
            yield from _check_issue(issue, spot, part_of(epic, "id"))
            names.append(spot)
    yield from (
        f"{name} is the ID of more than one. Every ID stays with its issue for good."
        for name, times in Counter(names).items()
        if times > 1
    )


def _check_epic(held: Any, where: str) -> Iterator[str]:
    """Say what's wrong with an epic, apart from its issues."""
    yield from check_parts(
        held, where, words=("title", "outcome"), others=("id", "issues")
    )
    if not EPIC_ID.fullmatch(str(part_of(held, "id"))):
        yield f"{where} needs an ID like E1."
    if not _issues_of(held):
        yield f"{where} needs a list of issues."
    yield from _check_text(held, where, ("title", "outcome"))


def _issues_of(epic: Any) -> list[Any]:
    """Return the issues of an epic, or none when there's no list."""
    issues = part_of(epic, "issues")
    return issues if isinstance(issues, list) else []


def _check_issue(held: Any, where: str, epic: Any) -> Iterator[str]:
    """Say what's wrong with one issue."""
    words = ("title", "plain", *PARTS)
    yield from check_parts(held, where, words=words, others=("id", "risks", *LISTS))
    found = ISSUE_ID.fullmatch(str(part_of(held, "id")))
    if not found or found[1] != epic:
        yield f"{where} needs an ID that starts with its epic's, like E1.2 in E1."
    for part in LISTS:
        yield from check_lines(part_of(held, part, []), part, where)
    if not part_of(held, "builds"):
        yield (
            f'{where} needs "builds", the IDs of the features it\'s for, or parts of '
            f'the look like "{DESIGN}buttons".'
        )
    yield from _check_text(held, where, words)
    if "`" in str(part_of(held, "plain")):
        yield f'{where} has code in "plain". Say it the way the person would.'
    risks = part_of(held, "risks")
    if not isinstance(risks, list):
        yield f'{where} needs "risks", a list. With nothing risky in it, it\'s empty.'
        return
    for number, risk in enumerate(risks, 1):
        yield from _check_risk(risk, f"{where}, risk {number}")


def _check_risk(held: Any, where: str) -> Iterator[str]:
    """Say what's missing from what the person is told about one risky change."""
    yield from check_parts(held, where, words=RISK, others=("kinds",))
    yield from _check_text(held, where, RISK)
    kinds = part_of(held, "kinds")
    if not isinstance(kinds, list) or not kinds or not {*map(str, kinds)} <= {*KINDS}:
        yield f'{where} needs "kinds", one or more of these: {", ".join(KINDS)}.'


def _check_text(held: Any, where: str, parts: tuple[str, ...]) -> Iterator[str]:
    """Say whether a title is too long, or words are hidden from the person."""
    if len(str(part_of(held, "title"))) > LONGEST_TITLE:
        yield f"{where} needs a title of {LONGEST_TITLE} characters at most."
    # A comment could also carry the marker of another issue.
    if any("<!--" in str(part_of(held, part)) for part in parts):
        yield f"{where} has a hidden comment. Take it out."


def _name_of(held: Any, otherwise: str) -> str:
    """Return what to call an epic or an issue in a message."""
    name = part_of(held, "id")
    return one_line(name) if has_words(name) else otherwise
