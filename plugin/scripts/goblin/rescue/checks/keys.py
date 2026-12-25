"""Find each key that people could have seen, and never pass on its value.

It looks in what visitors download, in the code and in every old commit. A key is
never tried, so this can't say whether it still works. The safe guess is that it
does. A key that's made to be public is named as fine.
"""

import base64
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath

from goblin.rescue.checks.result import Leak, Result, name_places
from goblin.rescue.checks.visitors import find_visitor_files
from goblin.rescue.files import App, Place, read_app
from goblin.rescue.key_names import SETTINGS, Key, find_keys
from goblin.safety.secrets import STAND_IN, UNKNOWN_KIND, find_secrets, looks_random

DOWNLOADED = "key that visitors download"
IN_CODE = "key in the code"
IN_HISTORY = "key in the history"

# Build tools copy a setting with a name like these into the site itself.
SENT_ALONG = re.compile(
    r"(?:NEXT_PUBLIC|VITE|REACT_APP|EXPO_PUBLIC|NUXT_PUBLIC|GATSBY|PUBLIC)_"
)
MADE_PUBLIC = re.compile(
    r"(?:pk_(?:live|test)_|pk\.eyJ|phc_|sb_publishable_)[\w.-]+"
    # Where an app sends its error reports.
    r"|https://\w+@[\w.-]+/\d+"
)
PUBLIC_NAME = re.compile(
    r"(?:^|_)(?:PUBLIC|PUBLISHABLE|ANON|DSN)(?:_|$)", re.IGNORECASE
)
PRIVATE_NAME = re.compile(r"PASSW(?:OR)?D|PWD|SECRET|SERVICE_ROLE", re.IGNORECASE)
GOOGLE = "a Google key"
SIGNED = "a signed token"
NAMELESS = " with no name"
SHORTEST_PASSWORD = 6
SHORTEST_KEY = 12
# Where build tools leave the site that visitors get.
BUILT = ("dist", "build", ".next/static", "web-build")


@dataclass
class Seen:
    """One value, and every place where it was seen. It never shows when printed."""

    value: str = field(repr=False)
    names: list[str] = field(default_factory=list)
    now: list[Place] = field(default_factory=list)
    before: list[Place] = field(default_factory=list)

    @property
    def kind(self) -> str:
        """Return what the shape of the value gives away, like a Stripe key."""
        kinds = (found.kind for found in find_secrets(self.value))
        return next((kind for kind in kinds if kind != UNKNOWN_KIND), "")

    @property
    def title(self) -> str:
        """Return a name that a person can look up, and what kind of key it is."""
        named = [name for name in self.names if not name.endswith(NAMELESS)]
        if not named:
            return self.names[0]
        return f"{named[0]} ({self.kind})" if self.kind else named[0]


def check_keys(app: App, folder: Path) -> Result:
    """Say where each exposed key is.

    Args:
        app: What was read of the app.
        folder: Where it was read, to look at a built site that's in there too.
    """
    result = Result()
    visitors = find_visitor_files(app.texts)
    seen: dict[str, Seen] = {}
    now = find_keys(App(texts=app.texts))
    for key in now:
        _note(seen, key).now.append(key.place)
    for key in _built_keys(folder, result):
        _note(seen, key).now.append(key.place)
        visitors.add(key.place.path)
    for key in find_keys(App(history=app.history)):
        _note(seen, key).before.append(key.place)
    seen.pop("", None)
    for each in filter(_is_real, seen.values()):
        _judge(each, visitors, committed=bool(app.history), result=result)
    known = {name for each in seen.values() for name in each.names}
    _judge_names([key for key in now if key.name not in known], result)
    return result


def _note(seen: dict[str, Seen], key: Key) -> Seen:
    """Return what's known about a key's value, with this name for it."""
    value = key.value.partition(" #")[0].strip().strip("\"'")
    each = seen.setdefault(value, Seen(value))
    if key.name not in each.names:
        each.names.append(key.name)
    return each


def _built_keys(folder: Path, result: Result) -> Iterator[Key]:
    """Find the keys in a site that was already built, by their shape alone."""
    for name in BUILT:
        for home in sorted([*folder.glob(name), *folder.glob(f"*/{name}")]):
            inside = home.relative_to(folder).as_posix()
            built = read_app(home)
            if any("over 1 MB" in each for each in built.unread):
                result.unsure.append(f"{Place(inside)}: some files are over 1 MB.")
            for line in built.lines():
                place = replace(line.place, path=f"{inside}/{line.place.path}")
                for found in find_secrets(line.text):
                    if found.kind != UNKNOWN_KIND:
                        yield Key(f"{found.title}{NAMELESS}", place, found.value)


def _judge(each: Seen, visitors: set[str], *, committed: bool, result: Result) -> None:
    """Say who a key is meant for, and who can see it."""
    if _is_public(each):
        result.fine.append(f"{each.title} is made to be public.")
        return
    downloaded = [place for place in each.now if place.path in visitors]
    if any(SENT_ALONG.match(name) for name in each.names):
        downloaded = downloaded or each.now
    if each.kind == GOOGLE and downloaded:
        result.unsure.append(
            f"{each.title} is in what every visitor downloads. That's normal for maps "
            "and Firebase, but only when Google's console limits what it opens."
        )
    elif downloaded:
        what = f"{each.title} is in what every visitor downloads."
        result.leaks.append(Leak(DOWNLOADED, what, name_places(downloaded)))
    else:
        _judge_code(each, committed=committed, result=result)


def _judge_code(each: Seen, *, committed: bool, result: Result) -> None:
    """Say whether a key that visitors don't get is still in the code or its past."""
    # A settings file is where a key belongs, as long as no commit holds the file.
    commits = {place.path for place in each.before}
    shared = [
        place
        for place in each.now
        if place.path in commits
        or not SETTINGS.fullmatch(PurePosixPath(place.path).name)
    ]
    if shared:
        what = f"{each.title} is in the code, for anyone who can open it."
        result.leaks.append(Leak(IN_CODE, what, name_places(shared)))
    elif each.before:
        what = f"{each.title} isn't in the code any more, and an old commit holds it."
        result.leaks.append(Leak(IN_HISTORY, what, name_places(each.before)))
    elif committed:
        result.fine.append(f"{each.title} is in a settings file that no commit holds.")
    else:
        result.unsure.append(
            f"{each.title} is in a settings file, where it belongs. There's no history "
            "here to show whether that file was ever shared."
        )


def _judge_names(keys: list[Key], result: Result) -> None:
    """Judge the settings that go into the site and whose value isn't here."""
    places: dict[str, list[Place]] = {}
    for key in keys:
        if SENT_ALONG.match(key.name) and not _has_public_name(key.name):
            places.setdefault(key.name, []).append(key.place)
    for name, found in places.items():
        what = f"{name} gets built into what every visitor downloads."
        if PRIVATE_NAME.search(name):
            result.leaks.append(Leak(DOWNLOADED, what, name_places(found)))
        else:
            result.unsure.append(f"{what} Ask whether what it opens is private.")


def _is_real(each: Seen) -> bool:
    """Say whether a value could open something, and isn't a stand-in."""
    if each.kind or looks_random(each.value) or MADE_PUBLIC.fullmatch(each.value):
        return True
    if STAND_IN.search(each.value) or "://" in each.value:
        return False
    private = any(PRIVATE_NAME.search(name) for name in each.names)
    return len(each.value) >= (SHORTEST_PASSWORD if private else SHORTEST_KEY)


def _is_public(each: Seen) -> bool:
    """Say whether a key is made to be seen by everyone."""
    if each.kind == SIGNED:
        return _role(each.value) == "anon"
    if MADE_PUBLIC.fullmatch(each.value):
        return True
    return not each.kind and any(map(_has_public_name, each.names))


def _has_public_name(name: str) -> bool:
    """Say whether a name calls its key public, apart from what a build tool adds."""
    return bool(PUBLIC_NAME.search(SENT_ALONG.sub("", name, count=1)))


def _role(token: str) -> str:
    """Return who a signed token says it's for. Supabase has a public one."""
    body = token.split(".")[1]
    try:
        held = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except ValueError:
        return ""
    # The shape of these tokens leaves room for nothing but names and values.
    return str(held.get("role", ""))
