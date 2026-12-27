"""Check the epics against the scope, the picks and the files in the repo.

An issue may build only what the person chose or picked, and may name only files that
are there when its turn comes.
"""

import re
from collections.abc import Iterator
from itertools import chain
from pathlib import Path

from goblin.design.parts import Look, short_name
from goblin.epic.data import DESIGN, Epic, Issue
from goblin.scope.choices import Choice, Scope

CODE = re.compile(r"`([^`\n]+)`")
# A block of code: its fence, its language and its lines. One that's never closed goes
# on to the end, as it does on GitHub.
BLOCK = re.compile(
    r"^[ \t]*(`{3,}|~{3,})[ \t]*([\w-]*)[^`\n]*\n(.*?)(?:^[ \t]*\1|\Z)",
    re.MULTILINE | re.DOTALL,
)
# Commands name files in the repo. Sample code names what it imports, for example.
COMMANDS = frozenset({"", "bash", "console", "sh", "shell", "zsh"})
# A path inside the repo. An address on the web or on the app's server isn't one.
PATH = re.compile(r"(?:\./)?(?:[\w.-]+/)+[\w.-]*|\./[\w.-]+")
SCRIPT = re.compile(r"(?:\./|scripts/).+")
WITH_AN_ENDING = re.compile(r".*\w\.[A-Za-z]\w*")


def _is_in(choice: Choice) -> bool:
    """Say whether anything of a feature is in the plan, or has to leave the app."""
    return any(size.adds for size in (*choice.kept, *choice.there))


def check_scope(epics: tuple[Epic, ...], scope: Scope) -> Iterator[str]:
    """Name every issue that builds something else, and every feature left out."""
    choices = {choice.feature.id: choice for choice in scope.choices}
    named = [
        (issue.id, feature)
        for epic in epics
        for issue in epic.issues
        for feature in issue.features
    ]
    for issue, feature in named:
        yield from _find_extra(issue, feature, choices)
    built = {feature for _, feature in named}
    for feature, choice in choices.items():
        if feature not in built and not choice.is_on_hold:
            yield from _find_missing(choice)


def _find_extra(issue: str, feature: str, choices: dict[str, Choice]) -> Iterator[str]:
    """Say when an issue builds something that isn't in the plan."""
    if feature not in choices:
        yield (
            f"{issue} builds {feature}, and the scope has no such feature. "
            f"It has: {', '.join(choices)}."
        )
    elif choices[feature].is_on_hold:
        choice = choices[feature]
        yield (
            f"{issue} builds {choice.feature.name}, which is on hold: {choice.waits} "
            "Leave the issue out until they say so. Then run scope.py go first."
        )
    elif not _is_in(choices[feature]):
        name = choices[feature].feature.name
        yield f"{issue} builds {name}, which isn't in this version."


def _find_missing(choice: Choice) -> Iterator[str]:
    """Say what about a feature that no issue is for still has to be done."""
    missing = choice.kept[len(choice.there) :]
    if any(size.adds for size in missing):
        yield f"No issue builds {choice.feature.name} (`{choice.feature.id}`)."
    if any(size.adds for size in choice.leaving):
        yield f"No issue takes out {choice.feature.name} (`{choice.feature.id}`)."


def check_look(epics: tuple[Epic, ...], look: Look) -> Iterator[str]:
    """Name every issue that builds what nobody picked, and every pick left out.

    A plan that changes nothing about the look doesn't have to carry out the picks.
    """
    built = set()
    known = {*look.parts, *map(short_name, look.bare)}
    for issue in chain.from_iterable(epic.issues for epic in epics):
        for name in issue.looks:
            built.add(name)
            if name not in known:
                asked = ", ".join(DESIGN + each for each in look.parts) or "nothing"
                yield (
                    f"{issue.id} builds {DESIGN}{name}, and the picks in DESIGN.md "
                    f"don't ask for it. They ask for: {asked}."
                )
    if built:
        yield from _find_left_out(built, look)


def _find_left_out(built: set[str], look: Look) -> Iterator[str]:
    """Name every pick that no issue builds, and every one that nobody could."""
    for name in sorted(look.newest - built):
        part = look.parts[name].name
        yield f"No issue builds the pick for {part} (`{DESIGN}{name}`)."
    for part in look.bare:
        yield (
            f"The pick for {part} has no words under it in DESIGN.md. Put them back "
            "from the block that the person pasted."
        )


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
        if issue.is_refactor:
            # A script named its files when they were there. It may have split them.
            continue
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
        for word in chain.from_iterable(map(str.split, _find_code(part))):
            # What follows a colon is a line or the name of a test.
            path = word.partition(":")[0]
            if PATH.fullmatch(path) and (
                SCRIPT.fullmatch(path) or WITH_AN_ENDING.fullmatch(path)
            ):
                yield _clean(path)


def _find_code(part: str) -> Iterator[str]:
    """Yield what's written as code, and each command in a block of them."""
    yield from CODE.findall(BLOCK.sub("", part))
    for _, language, lines in BLOCK.findall(part):
        if language.lower() in COMMANDS:
            for line in lines.splitlines():
                if not line.lstrip().startswith("#"):
                    yield line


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
