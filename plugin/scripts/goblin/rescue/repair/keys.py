"""Replace a key that leaked, in the order that keeps the app running.

The new key comes first, then the website and the server move to it, then the phone
app, and only then the old key is turned off. Until that moment every step can be
undone. Tidying the history comes last, because a dead key in it opens nothing.

A key that someone is misusing is turned off first. No step here ever sees a key: the
person makes it, saves it and turns it off at the service that it belongs to.
"""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from goblin.rescue.checks.keys import DOWNLOADED, IN_CODE, IN_HISTORY, check_keys
from goblin.rescue.checks.result import Leak
from goblin.rescue.files import App, read_app
from goblin.rescue.repair.ledger import LedgerError

KEY_KINDS = (DOWNLOADED, IN_CODE, IN_HISTORY)
NEW, MOVE, RELEASE, RETIRE, TIDY = "new", "move", "release", "retire", "tidy"
STEPS = (NEW, MOVE, RELEASE, RETIRE, TIDY)

# The words that the audit puts after the name of a key.
AFTER_NAME = re.compile(r" (?:is in|isn't in|gets built into) .*", re.DOTALL)
PHONE_FILE = re.compile(
    r"(?:.*/)?(?:AndroidManifest\.xml|Info\.plist|Podfile|pubspec\.yaml|eas\.json"
    r"|capacitor\.config\.\w+|[^/]+\.xcodeproj/.+)"
)
PHONE_PACKAGE = re.compile(r'"(?:expo|react-native|@capacitor/core)"\s*:')

NOT_A_KEY = "Number {} isn't a key. This order is only for keys."
OTHER_STEP = 'The next step for {} is "{}", and not "{}".'
FINISHED = "Everything is done for {}."
STILL_THERE = (
    "{} is still in the code or in what visitors download, so this step isn't done: {}."
)
IN_USE = (
    "The code still holds {}: {}. If the app needs it, run this again with "
    "--no-unused, and it gets a new one first. If nothing does, take it out of the "
    "code first."
)
ASK_FIRST = (
    "Turning a key off can't be undone, so it needs a yes of its own. Show the person "
    "who would be cut off, ask, keep their answer with approvals.py record old-key, "
    "and give its id with --message."
)

SAY = {
    NEW: (
        "Ask the person to make a new key for {name} at the service that it belongs "
        "to, and to save it in the settings where the server runs. Never take it in "
        "chat, and never put it in the code. The old key keeps working.",
        "Delete the new key. Nothing uses it yet.",
    ),
    MOVE: (
        "In one small pull request, take {name} out of the code and let the server "
        "read it from its settings.{ask_server} Put that online, and try the part of "
        "the app that uses it.",
        "Put the last version back online. The old key still works.",
    ),
    RELEASE: (
        "Release a version of the phone app without {name} in it. Old versions stay "
        "on people's phones and go on using the old key, so leave that on. Wait until "
        "the store shows that most people have the new version.",
        "Nothing to undo. Both keys work, so old and new versions do too.",
    ),
    RETIRE: (
        "Show the person this first:\n\n{page}\n"
        "{look_up}Ask whether anything outside this code uses the same key. Keep their "
        "yes with approvals.py record old-key, and only then ask them to turn off the "
        "old key at its service.",
        "This can't be undone. Whoever is cut off needs the new key, or the new "
        "version of the app.",
    ),
    TIDY: (
        "The old key opens nothing any more, so the copies in the history do no harm. "
        "I recommend leaving them. Taking them out rewrites every commit, and "
        "everyone with a copy of the code has to get a new one.",
        "Rewriting the history can't be undone without the backup.",
    ),
}
FROM_SERVER = (
    " Visitors download it today, so the site has to ask the server, and only the "
    "server uses the key."
)
ONLY_IN_HISTORY = (
    "The code doesn't hold this key any more, so ask the person first whether anything "
    "still uses it. If nothing does, say so with --unused, and it can be turned off "
    "without a new one."
)
LOOK_UP = (
    "Look up in the store how many people still have an old version of the phone app, "
    "and say the number. "
)
PAGE = """\
# Turn off the old key?

It's number {number} on the list: {name}. These are cut off when it's turned off:

{cut_off}

{why}This can't be undone. Should the old key be turned off now?
"""
MISUSED = (
    "Someone is misusing this key, so I recommend turning it off right away, even "
    "though that stops part of the app. "
)


@dataclass(frozen=True)
class Replacing:
    """How far one key is, and what's special about it."""

    number: int
    name: str
    kind: str
    # The person says that nothing uses the key any more.
    unused: bool = False
    misused: bool = False
    phones: bool = False
    done: tuple[str, ...] = ()

    @property
    def order(self) -> list[str]:
        """Return the steps in the order that cuts off the fewest people."""
        moving = [] if self.unused else [NEW, MOVE, *([RELEASE] if self.phones else [])]
        first = [RETIRE, *moving] if self.misused else [*moving, RETIRE]
        return [*first, TIDY]

    @property
    def next(self) -> str | None:
        """Return the first step that isn't done."""
        return next((step for step in self.order if step not in self.done), None)

    def describe(self) -> str:
        """Say what to do next, how to undo it, and what comes after."""
        if self.next is None:
            return FINISHED.format(self.name)
        what, undo = SAY[self.next]
        after = self.order[self.order.index(self.next) + 1 :]
        lines = [
            f"Next for {self.name}: {self.next}",
            "",
            what.format(
                name=self.name,
                ask_server=FROM_SERVER if self.kind == DOWNLOADED else "",
                page=self.page(),
                look_up=LOOK_UP if self.phones and RELEASE in self.done else "",
            ),
            "",
            f"**How to undo it:** {undo}",
        ]
        if self.kind == IN_HISTORY and self.next == NEW:
            lines += ["", ONLY_IN_HISTORY]
        if left := [step for step in after if step not in self.done]:
            lines += ["", f"After that: {', '.join(left)}."]
        return "\n".join(lines)

    def page(self) -> str:
        """Write what the person reads before the old key is turned off."""
        return PAGE.format(
            number=self.number,
            name=self.name,
            cut_off="\n".join(f"- {who}" for who in self.cut_off()),
            why=MISUSED if self.misused else "",
        )

    def cut_off(self) -> Iterator[str]:
        """Name everyone who loses something when the old key is turned off."""
        if not self.unused and MOVE not in self.done:
            yield (
                "Everyone who uses the app: the part that needs this key stops until "
                "the new one is in place."
            )
        if self.phones and RELEASE not in self.done:
            yield "Everyone with the phone app, until they have a new version."
        elif self.phones:
            yield "Everyone who still has an old version of the phone app."
        yield (
            "Anything outside this code that uses the same key, like a script, an "
            "automation or a helper's computer."
        )


def read_key(number: int, leak: Leak, app: App, held: Mapping[str, Any]) -> Replacing:
    """Return how far a key is.

    Args:
        number: Its number on the list of leaks.
        leak: What the audit said about it.
        app: The app's code, which shows whether there's a phone app.
        held: What's known from before.

    Raises:
        LedgerError: This leak isn't a key.
    """
    if leak.kind not in KEY_KINDS:
        raise LedgerError(NOT_A_KEY.format(number))
    return Replacing(
        number=number,
        name=_name(leak),
        kind=leak.kind,
        unused=bool(held.get("unused")),
        misused=bool(held.get("misused")),
        phones=bool(held.get("phones", has_phone_app(app))),
        done=tuple(step for step in STEPS if step in held.get("done", ())),
    )


def finish(key: Replacing, step: str, folder: Path, asked: str | None) -> Replacing:
    """Return the key with one more step done.

    Args:
        key: How far it is.
        step: The step that was done.
        folder: The app's code, as it is after the step.
        asked: The person's message that says yes to turning the old key off.

    Raises:
        LedgerError: Another step comes first, or this one isn't done.
        OSError: The code can't be read.
    """
    if key.next is None:
        raise LedgerError(FINISHED.format(key.name))
    if step != key.next:
        raise LedgerError(OTHER_STEP.format(key.name, key.next, step))
    if step == RETIRE and asked is None:
        raise LedgerError(ASK_FIRST)
    if step in {MOVE, RELEASE} and (where := find_in_code(folder, key.name)):
        raise LedgerError(STILL_THERE.format(key.name, where))
    return replace(key, done=(*key.done, step))


def refuse_in_use(key: Replacing, app: App, folder: Path) -> None:
    """Stop when a key that nothing uses is about to go, and the code still holds it.

    Raises:
        LedgerError: The code holds it. The message says where.
        OSError: The code can't be read.
    """
    if (
        key.unused
        and key.next == RETIRE
        and (where := _look_for(key.name, app, folder))
    ):
        raise LedgerError(IN_USE.format(key.name, where))


def find_in_code(folder: Path, name: str) -> str | None:
    """Say where a key still is, apart from old commits."""
    return _look_for(name, read_app(folder), folder)


def _look_for(name: str, app: App, folder: Path) -> str | None:
    """Return the first place in the code that holds a key."""
    leaks = check_keys(app, folder).leaks
    there = (
        leak.where for leak in leaks if leak.kind != IN_HISTORY and _name(leak) == name
    )
    return next(there, None)


def has_phone_app(app: App) -> bool:
    """Say whether the code holds an app that people install on a phone."""
    return any(map(PHONE_FILE.fullmatch, app.names)) or any(
        PHONE_PACKAGE.search(text)
        for path, text in app.texts.items()
        if path.endswith("package.json")
    )


def _name(leak: Leak) -> str:
    """Return the name that the audit gave a key."""
    return AFTER_NAME.sub("", leak.what)
