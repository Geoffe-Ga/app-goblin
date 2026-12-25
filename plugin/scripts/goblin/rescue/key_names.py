"""Find the names of an app's keys, and where each one is. Never pass on a value."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from goblin.rescue.files import App, Line, Place
from goblin.safety.secrets import find_secrets, looks_random

KEY_WORDS = frozenset(
    {
        "apikey",
        "credential",
        "credentials",
        "dsn",
        "key",
        "passwd",
        "password",
        "pwd",
        "secret",
        "token",
    }
)
# People make up a password, so it's shorter than a key and less random.
PASSWORDS = frozenset({"passwd", "password", "pwd", "secret"})
WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")
# An address that holds a password goes by names like these.
ADDRESS_NAME = re.compile(
    r"(?:DATABASE|DB|POSTGRES\w*|MYSQL|MONGO\w*|REDIS)_(?:URL|URI)", re.IGNORECASE
)
# A file of settings: NAME=value on each line.
SETTINGS = re.compile(r"\.env(?:\.[\w.-]+)?")
SETTING = re.compile(r"\s*(?:export\s+)?([A-Za-z_]\w{0,80})\s{0,5}=\s{0,5}(.*)")
# Code that asks for a setting by its name.
ASKED_FOR = re.compile(
    r"""(?:\b(?:process|import\.meta)\.env(?:\.|\[["'])
    |\bos\.environ(?:\.get\(|\[)["']
    |\bos\.getenv\(["']
    |\bDeno\.env\.get\(["']
    |\benv\(["']
    |\bsecrets\.)([A-Za-z_]\w{0,80})""",
    re.VERBOSE,
)
# Code that holds the value itself, like apiKey: "..." or KEY: string = "...".
HELD = re.compile(
    r"""\b([A-Za-z_][\w-]{0,80})["']?\s{0,5}(?::\s{0,5}string\s{0,5})?
    (?:=|:)\s{0,5}["'`]([^\s"'`]{6,2000})["'`]""",
    re.VERBOSE,
)


@dataclass(frozen=True)
class Key:
    """One key in one place. Its value never shows when this is printed."""

    name: str
    place: Place
    value: str = field(default="", repr=False)


def find_keys(app: App) -> list[Key]:
    """Name each key in the files, then each one that's only in the history."""
    now = list(_keys_in(app.lines()))
    names = {key.name for key in now}
    # A name alone in an old commit says little. A value there still works.
    old = (key for key in _keys_in(app.history) if key.value)
    return now + [key for key in old if key.name not in names]


def is_key_name(name: str) -> bool:
    """Say whether a name is one that people give to a key."""
    return not _words(name).isdisjoint(KEY_WORDS) or bool(ADDRESS_NAME.search(name))


def _words(name: str) -> set[str]:
    """Split a name like apiKey or API_KEY into its words."""
    return {word.lower() for word in WORDS.findall(name)}


def _is_key(name: str, value: str) -> bool:
    """Say whether code that gives this name this value holds a key."""
    if any(find_secrets(value)):
        return True
    made_up = re.search(r"\d", value) and not _words(name).isdisjoint(PASSWORDS)
    return is_key_name(name) and (looks_random(value) or bool(made_up))


def _keys_in(lines: Iterable[Line]) -> Iterator[Key]:
    """Name each key on each line once."""
    for line in lines:
        seen = dict(_named_keys(line))
        for name, value in seen.items():
            yield Key(name, line.place, value)
        for found in find_secrets(line.text):
            if not any(found.value in value for value in seen.values()):
                yield Key(f"{found.title} with no name", line.place, found.value)


def _named_keys(line: Line) -> Iterator[tuple[str, str]]:
    """Return the name and the value of each key on a line."""
    for name in ASKED_FOR.findall(line.text):
        if is_key_name(name):
            yield name, ""
    if SETTINGS.fullmatch(PurePosixPath(line.place.path).name):
        if (setting := SETTING.match(line.text)) and (
            is_key_name(setting[1]) or any(find_secrets(setting[2]))
        ):
            yield setting[1], setting[2]
        return
    for name, value in HELD.findall(line.text):
        if _is_key(name, value):
            yield name, value
