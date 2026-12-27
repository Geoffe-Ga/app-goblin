"""Say what App Goblin knows about building each kind of app.

    list        every kind, with its label
    show KIND   its label and limits, then how it's built
    ready KIND  say whether an app of this kind may be built

Each kind is a folder in plugin/packs, with a pack.json in it. A kind without
one gets the label "not yet", because planning works for it all the same.
Exit codes: 0 done, 1 stopped, and why, 2 wrong command.
"""

import argparse
import json
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PACKS = Path(__file__).resolve().parent.parent / "packs"
FILE = "pack.json"
PROVEN, EXPERIMENTAL, NOT_YET = "proven", "experimental", "not yet"
WARNINGS = {
    EXPERIMENTAL: "No app of this kind has gone from idea to live with App Goblin yet.",
    NOT_YET: "App Goblin can plan this kind of app, and can't build it yet.",
}
MISSING = (
    "What's missing for it: a first version to start from, a way to open it and see"
    " that it works, and steps to get it to people."
)
INSTEAD = (
    "The plan is theirs to keep. They can wait until App Goblin learns this kind, take"
    " the plan to someone who builds it, or plan a web app if that would do the job."
)


class PackError(Exception):
    """A pack can't be trusted. The message says why."""


@dataclass(frozen=True)
class Language:
    """A language, what it does in this kind of app, and how it's checked."""

    name: str
    job: str
    checks: dict[str, str]


@dataclass(frozen=True)
class Build:
    """What it takes to build one kind of app."""

    languages: tuple[Language, ...]
    hosting: tuple[str, ...]
    skeleton: Path


@dataclass(frozen=True)
class Pack:
    """One kind of app: how far it's proven, what it can't do and how it's built.

    A proven kind has the link to an app that went live. A kind that can't be
    built yet has no build.
    """

    kind: str
    name: str
    covers: str
    label: str
    limits: tuple[str, ...]
    proof: str | None = None
    build: Build | None = None


def kinds(folder: Path = PACKS) -> list[str]:
    """Return every kind that has a pack."""
    return sorted(path.parent.name for path in folder.glob(f"*/{FILE}"))


def load(kind: str, folder: Path = PACKS) -> Pack:
    """Read one pack.

    Raises:
        PackError: It lacks something it should hold.
    """
    home = folder / kind
    try:
        held = json.loads((home / FILE).read_text(encoding="utf-8"))
        label = _label(held)
        pack = Pack(
            kind=kind,
            name=_text(held, "name"),
            covers=_text(held, "covers"),
            label=label,
            limits=_lines(held, "limits"),
            proof=_link(held, "proof") if label == PROVEN else None,
            build=None if label == NOT_YET else _build(home, held),
        )
    except (OSError, ValueError) as error:
        raise PackError(
            f"The {kind} pack is damaged: {error}. Remove the plugin and add it again."
        ) from error
    return pack


def describe(pack: Pack) -> Iterator[str]:
    """Write a pack out, with what the person should hear before they choose it."""
    yield f"# {pack.name}: {pack.label}"
    yield pack.covers
    if pack.proof:
        yield f"\nThis one went live: {pack.proof}"
        yield "\n## Known limits"
        yield from _bullets(pack.limits)
    else:
        yield "\n## Say this before they choose it"
        yield from _bullets((*_warn(pack.label), *pack.limits))
        yield "\nThen ask whether to go on. Planning works for every kind."
    if pack.build:
        yield from _describe_build(pack.build)


def describe_unknown(kind: str, known: Iterable[str]) -> Iterator[str]:
    """Say what holds for a kind that nobody has written a pack for."""
    yield f"# {kind!r}: {NOT_YET}"
    yield f"There's no pack by that name. These have one: {', '.join(known)}."
    yield "If one of them is what they mean, show that one."
    yield "\n## Otherwise, say this before they choose it"
    yield from _bullets(_warn(NOT_YET))
    yield "\nThen ask whether to go on. Planning works for every kind."


def check_ready(kind: str, folder: Path = PACKS) -> str:
    """Say that an app of this kind may be built.

    Raises:
        PackError: It can't be built yet, or its pack is damaged.
    """
    known = kinds(folder)
    if kind not in known:
        named = f"There's no pack for {kind!r}. If one of these is what it runs on,"
        start = f"{named} name that one: {', '.join(known)}. Otherwise, stop here."
    elif load(kind, folder).label == NOT_YET:
        start = "Stop here."
    else:
        return f"An app of the kind {kind!r} can be built."
    raise PackError(" ".join((start, *_warn(NOT_YET), INSTEAD)))


def _warn(label: str) -> tuple[str, ...]:
    """Return what comes before the limits of a kind that isn't proven."""
    return (WARNINGS[label], MISSING) if label == NOT_YET else (WARNINGS[label],)


def _describe_build(build: Build) -> Iterator[str]:
    """Write out how a kind is built."""
    yield "\n## Languages and checks"
    for language in build.languages:
        yield f"{language.name}. {language.job}"
        yield from _bullets(f"{what}: {how}" for what, how in language.checks.items())
    yield "\n## Hosting"
    yield from _bullets(build.hosting)
    yield f"\n## First skeleton\nRead {build.skeleton}"


def _bullets(lines: Iterable[str]) -> Iterator[str]:
    """Write each line as one of a list."""
    return (f"- {line}" for line in lines)


def _value(held: Any, key: str, wanted: type) -> Any:
    """Return what a pack holds under a key, and refuse a gap or another type."""
    value = held.get(key) if isinstance(held, dict) else None
    if not value or not isinstance(value, wanted):
        raise ValueError(f"it has no {key}")
    return value


def _text(held: Any, key: str) -> str:
    """Return some words."""
    return str(_value(held, key, str))


def _lines(held: Any, key: str) -> tuple[str, ...]:
    """Return a list of words that isn't empty."""
    lines = _value(held, key, list)
    if not all(isinstance(line, str) and line for line in lines):
        raise ValueError(f"not every line of its {key} is words")
    return tuple(lines)


def _label(held: Any) -> str:
    """Return how far a kind is proven, in one of the three words for it."""
    label = _text(held, "label")
    if label not in {PROVEN, *WARNINGS}:
        raise ValueError(f"{label!r} isn't a label")
    return label


def _link(held: Any, key: str) -> str:
    """Return the address of a page."""
    link = _text(held, key)
    if not re.fullmatch(r"https://[^\s/]+\.\S+", link):
        raise ValueError(f"its {key} isn't a link")
    return link


def _build(home: Path, held: Any) -> Build:
    """Read how a kind is built."""
    return Build(
        languages=tuple(map(_language, _value(held, "languages", list))),
        hosting=_lines(held, "hosting"),
        skeleton=_file(home, _text(held, "skeleton")),
    )


def _language(held: Any) -> Language:
    """Read one language and its checks."""
    checks = _value(held, "checks", dict)
    return Language(
        name=_text(held, "name"),
        job=_text(held, "job"),
        checks={what: _text(checks, what) for what in checks},
    )


def _file(home: Path, name: str) -> Path:
    """Return a file that the pack names, once it's known to be there."""
    path = home / name
    if not path.is_file():
        raise ValueError(f"{name} isn't there")
    return path


def main(argv: list[str] | None = None, folder: Path = PACKS) -> int:
    """List the packs or show one."""
    parser = argparse.ArgumentParser(
        description="Say what App Goblin knows about building each kind of app."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="every kind, with its label")
    show = commands.add_parser("show", help="its limits, then how it's built")
    ready = commands.add_parser("ready", help="say whether it may be built")
    for command in (show, ready):
        command.add_argument("kind", help="a name like web-app, or any other kind")
    options = parser.parse_args(argv)
    known = kinds(folder)
    try:
        if options.command == "list":
            packs = [load(kind, folder) for kind in known]
            lines = [f"{pack.kind} ({pack.label}): {pack.covers}" for pack in packs]
        elif options.command == "ready":
            lines = [check_ready(options.kind, folder)]
        elif options.kind in known:
            lines = [*describe(load(options.kind, folder))]
        else:
            lines = [*describe_unknown(options.kind, known)]
    except PackError as error:
        print(error, file=sys.stderr)
        return 1
    print(*lines, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
