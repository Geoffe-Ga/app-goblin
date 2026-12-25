"""Check the epics against the scope, and against the files in the repo.

An issue may build only what the person chose, and may name only files that are
there when its turn comes.
"""

import re
from collections.abc import Iterator
from itertools import chain
from pathlib import Path

from goblin.epic.data import Epic, Issue
from goblin.scope.choices import Choice, Scope

CODE = re.compile(r"`([^`\n]+)`")
# A path inside the repo. An address on the web or on the app's server isn't one.
PATH = re.compile(r"(?:\./)?(?:[\w.-]+/)+[\w.-]*|\./[\w.-]+")
SCRIPT = re.compile(r"(?:\./|scripts/).+")
WITH_AN_ENDING = re.compile(r".*\w\.[A-Za-z]\w*")


def is_in(choice: Choice) -> bool:
    """Say whether anything of a feature is in the plan."""
    return any(size.adds for size in choice.kept)


def check_scope(epics: tuple[Epic, ...], scope: Scope) -> Iterator[str]:
    """Name every issue that builds something else, and every feature left out."""
    choices = {choice.feature.id: choice for choice in scope.choices}
    built = set()
    for issue in chain.from_iterable(epic.issues for epic in epics):
        for feature in issue.builds:
            built.add(feature)
            if feature not in choices:
                yield (
                    f"{issue.id} builds {feature}, and the scope has no such feature. "
                    f"It has: {', '.join(choices)}."
                )
            elif not is_in(choices[feature]):
                name = choices[feature].feature.name
                yield f"{issue.id} builds {name}, which isn't in this version."
    for feature, choice in choices.items():
        if is_in(choice) and feature not in built:
            yield f"No issue builds {choice.feature.name} (`{feature}`)."


def check_order(epics: tuple[Epic, ...]) -> Iterator[str]:
    """Name every issue that waits for one that doesn't come before it."""
    before: set[str] = set()
    for issue in chain.from_iterable(epic.issues for epic in epics):
        for other in issue.waits_for:
            if other not in before:
                yield f"{issue.id} waits for {other}, which doesn't come before it."
        before.add(issue.id)


def check_files(epics: tuple[Epic, ...], app: Path) -> Iterator[str]:
    """Name every file or script that won't be there when an issue needs it.

    One that an earlier issue makes counts only if this issue waits for that one.
    """
    made: dict[str, frozenset[str]] = {}
    for issue in chain.from_iterable(epic.issues for epic in epics):
        own = map(_clean, issue.makes)
        earlier = (made.get(other, frozenset()) for other in issue.waits_for)
        made[issue.id] = frozenset(chain(own, *earlier))
        for name in dict.fromkeys(_named(issue)):
            if name not in made[issue.id] and not _is_there(app, name):
                yield (
                    f"{issue.id} names {name}, which isn't in the repo, and no issue "
                    'that it waits for makes it. If this issue does, add it to "makes".'
                )
        for name in issue.makes:
            if not _stays_inside(app, name):
                yield f"{issue.id} makes {name}, which isn't a place in the repo."


def _named(issue: Issue) -> Iterator[str]:
    """Yield each file an issue lists, and each one its words name as code."""
    yield from map(_clean, issue.files)
    for part in issue.parts.values():
        for code in CODE.findall(part):
            for word in code.split():
                # What follows a colon is a line or the name of a test.
                path = word.partition(":")[0]
                if PATH.fullmatch(path) and (
                    SCRIPT.fullmatch(path) or WITH_AN_ENDING.fullmatch(path)
                ):
                    yield _clean(path)


def _clean(name: str) -> str:
    """Write one path in one way."""
    return name.strip().removeprefix("./").rstrip("/")


def _is_there(app: Path, name: str) -> bool:
    """Say whether the repo has this file or folder."""
    return _stays_inside(app, name) and (app / name).exists()


def _stays_inside(app: Path, name: str) -> bool:
    """Say whether a path leads to a place in the repo."""
    top = app.resolve()
    return (top / name).resolve().is_relative_to(top) and _clean(name) != ""
