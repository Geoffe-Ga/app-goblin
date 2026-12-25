"""Say what App Goblin knows about building each kind of app.

    list        every kind, one on each line
    show KIND   its languages, checks, hosting, known limits and first skeleton

Each kind is a folder in plugin/packs, with a pack.json in it.
Exit codes: 0 done, 1 there's no such pack or it's damaged, 2 wrong command.
"""

import argparse
import json
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PACKS = Path(__file__).resolve().parent.parent / "packs"
FILE = "pack.json"


class PackError(Exception):
    """There's no such pack, or it can't be trusted. The message says which."""


@dataclass(frozen=True)
class Language:
    """A language, what it does in this kind of app, and how it's checked."""

    name: str
    job: str
    checks: dict[str, str]


@dataclass(frozen=True)
class Pack:
    """What it takes to build one kind of app, and what it can't do."""

    kind: str
    name: str
    covers: str
    languages: tuple[Language, ...]
    hosting: tuple[str, ...]
    skeleton: Path
    limits: tuple[str, ...]


def kinds(folder: Path = PACKS) -> list[str]:
    """Return every kind that has a pack."""
    return sorted(path.parent.name for path in folder.glob(f"*/{FILE}"))


def load(kind: str, folder: Path = PACKS) -> Pack:
    """Read one pack.

    Raises:
        PackError: No pack has this name, or it lacks something it should hold.
    """
    known = kinds(folder)
    if kind not in known:
        raise PackError(
            f"There's no pack for {kind!r}. These have one: {', '.join(known)}."
        )
    home = folder / kind
    try:
        held = json.loads((home / FILE).read_text(encoding="utf-8"))
        pack = Pack(
            kind=kind,
            name=_text(held, "name"),
            covers=_text(held, "covers"),
            languages=tuple(map(_language, _value(held, "languages", list))),
            hosting=_lines(held, "hosting"),
            skeleton=_file(home, _text(held, "skeleton")),
            limits=_lines(held, "limits"),
        )
    except (OSError, ValueError) as error:
        raise PackError(
            f"The {kind} pack is damaged: {error}. Remove the plugin and add it again."
        ) from error
    return pack


def describe(pack: Pack) -> Iterator[str]:
    """Write a pack out, with its limits ahead of how it's built."""
    yield f"# {pack.name}"
    yield pack.covers
    yield "\n## Known limits"
    yield from _bullets(pack.limits)
    yield "\n## Languages and checks"
    for language in pack.languages:
        yield f"{language.name}. {language.job}"
        yield from _bullets(f"{what}: {how}" for what, how in language.checks.items())
    yield "\n## Hosting"
    yield from _bullets(pack.hosting)
    yield f"\n## First skeleton\nRead {pack.skeleton}"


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
    commands.add_parser("list", help="every kind, one on each line")
    show = commands.add_parser("show", help="everything about one kind")
    show.add_argument("kind", help="a name from the list, like web-app")
    options = parser.parse_args(argv)
    try:
        if options.command == "show":
            lines = [*describe(load(options.kind, folder))]
        else:
            packs = [load(kind, folder) for kind in kinds(folder)]
            lines = [f"{pack.kind}: {pack.covers}" for pack in packs]
    except PackError as error:
        print(error, file=sys.stderr)
        return 1
    print(*lines, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
