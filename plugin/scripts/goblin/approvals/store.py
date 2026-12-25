"""Keep a pointer to each yes: which message, for what, and a fingerprint of it.

The fingerprint is taken when the files are shown, so a yes can't cover a version
the person never saw. The pointer isn't the yes. That's the person's own message.
"""

import hashlib
import json
import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from goblin.approvals.risks import RISKS_FILE, read_risks
from goblin.approvals.source import MESSAGE, ApprovalError, Yes, confirm
from goblin.state.github_state import STATE_FILE
from goblin.state.look import PLANNING_FOLDER

# Every step that waits for a yes, and the files that yes always covers. The last
# two belong to a half-built app. A step with no file here needs one named.
COVERS: dict[str, tuple[str, ...]] = {
    "interview": ("IDEA.md",),
    "decisions": ("DECISIONS.md",),
    "scope": ("SCOPE.md", "SPEC.md"),
    "setup": (),
    "epic": (RISKS_FILE,),
    "design": ("DESIGN.md",),
    "launch": (),
    "leaks": (),
    "refactor": (),
}
# A bare id looks like a key to the scanners that check each commit.
POINTER = "chat:"
FILE_NAME = re.compile(r"\w[\w.-]*(?:/\w[\w.-]*)*", re.ASCII)
WAITING, APPROVALS = "waiting", "approvals"

Shown = dict[str, str]
# Returns what a planning file holds, or None when it isn't there.
Reader = Callable[[str], bytes | None]


def ask(app: Path, step: str, extra: Iterable[str] = ()) -> list[str]:
    """Take the fingerprint of what the person is about to see.

    Returns:
        The files to show them, named from the planning folder.

    Raises:
        ApprovalError: A file is missing, the list of risks leaves something out,
            or the state file is damaged.
        OSError: A file can't be read or written.
    """
    folder = _planning_folder(app)
    names = sorted({*COVERS[step], *extra})
    if not names:
        raise ApprovalError(f"Name the file that shows what the {step} yes covers.")
    if not all(_can_cover(name) for name in names):
        raise ApprovalError(f"Name each file from {PLANNING_FOLDER}, like SPEC.md.")
    read = _read_folder(folder)
    held = _contents(read, names)
    if missing := [name for name in names if name not in held]:
        raise ApprovalError(f"{_list(missing)} isn't in {folder}, or it's empty.")
    if RISKS_FILE in held:
        read_risks(held[RISKS_FILE])
    state = _read_state(read)
    shown = {name: fingerprint(words) for name, words in held.items()}
    state[WAITING][step] = {"files": shown}
    _write_state(folder, state)
    return names


def record(app: Path, step: str, yes: Yes) -> list[str]:
    """Store which message said yes to what was shown.

    Returns:
        The files the yes covers.

    Raises:
        ApprovalError: Nothing was shown, or it has changed since.
        OSError: A file can't be read or written.
    """
    folder = _planning_folder(app)
    read = _read_folder(folder)
    state = _read_state(read)
    if step not in state[WAITING]:
        raise ApprovalError(f"Nothing was shown for the {step} yes. Show it first.")
    # The state is only saved with the yes, so a refusal leaves the entry waiting.
    shown = _shown(state[WAITING].pop(step))
    if changed := _changed(_contents(read, shown), shown):
        raise ApprovalError(
            f"{_list(changed)} changed after it was shown. Show it and ask again."
        )
    state[APPROVALS][step] = {"message": f"{POINTER}{yes.message}", "files": shown}
    _write_state(folder, state)
    return sorted(shown)


def check(
    app: Path, step: str, held: str | None, needed: Iterable[str] = ()
) -> list[str]:
    """Say which files a yes covers, if it still counts.

    Raises:
        ApprovalError: It doesn't count, and why.
        OSError: A file can't be read.
    """
    return sorted(check_with(_read_folder(_planning_folder(app)), step, held, needed))


def check_with(
    read: Reader, step: str, held: str | None, needed: Iterable[str] = ()
) -> dict[str, bytes]:
    """Return what a yes covers, word for word, if it still counts.

    Args:
        read: Reads one planning file.
        step: The step that needs the yes.
        held: The person's message, which the caller read in chat.
        needed: More files that the yes has to cover.

    Raises:
        ApprovalError: The yes is missing, isn't the person's message, doesn't
            cover it, or no longer counts.
    """
    approvals = _read_state(read)[APPROVALS]
    if step not in approvals:
        raise ApprovalError(f"No {step} yes is recorded. Show it and ask.")
    shown = _shown(approvals[step])
    message = _message(approvals[step])
    if outside := sorted({*COVERS[step], *needed} - {*shown}):
        raise ApprovalError(f"The {step} yes didn't cover {_list(outside)}. Ask again.")
    now = _contents(read, shown)
    if changed := _changed(now, shown):
        raise ApprovalError(
            f"{_list(changed)} changed after the {step} yes. "
            "Show what changed and ask again."
        )
    confirm(message, held)
    return now


def steps_with_a_yes(read: Reader) -> frozenset[str]:
    """Name every step that has a yes on record, whether or not it still counts."""
    return frozenset(_read_state(read)[APPROVALS])


def fingerprint(held: bytes) -> str:
    """Return a short stand-in for a file, which any edited word changes.

    Git can swap line endings from one computer to the next, so they don't count.
    """
    words = held.replace(b"\r\n", b"\n")
    return f"sha256:{hashlib.sha256(words).hexdigest()}"


def _can_cover(name: str) -> bool:
    """Say whether a name stays in the folder, and isn't the state file's own."""
    return FILE_NAME.fullmatch(name) is not None and name != STATE_FILE


def _planning_folder(app: Path) -> Path:
    """Find where the app's planning files are."""
    folder = app / PLANNING_FOLDER
    if not folder.is_dir():
        raise ApprovalError(f"There's no {PLANNING_FOLDER} in {app}.")
    return folder


def _read_folder(folder: Path) -> Reader:
    """Return a way to read the planning files in a folder."""

    def read(name: str) -> bytes | None:
        path = folder / name
        if path.resolve() != folder.resolve() / name:
            raise ApprovalError(f"{name} is a link. Put the file itself there.")
        return path.read_bytes() if path.is_file() else None

    return read


def _contents(read: Reader, names: Iterable[str]) -> dict[str, bytes]:
    """Read each file that's there with something in it."""
    return {name: held for name in names if (held := read(name))}


def _changed(now: dict[str, bytes], shown: Shown) -> list[str]:
    """Name the files that are gone or aren't what was shown."""
    return [
        name
        for name in sorted(shown)
        if name not in now or fingerprint(now[name]) != shown[name]
    ]


def _shown(entry: Any) -> Shown:
    """Return the files in one entry. Anyone can edit the state file, so check it."""
    files = entry.get("files") if isinstance(entry, dict) else None
    if not files or not isinstance(files, dict) or not all(map(_can_cover, files)):
        raise _damaged()
    return dict(files)


def _message(entry: dict[str, Any]) -> str:
    """Return the id in one entry, and never a sentence that someone put there."""
    where, _, message = str(entry.get("message")).partition(POINTER)
    if where or not MESSAGE.fullmatch(message):
        raise _damaged()
    return message


def _read_state(read: Reader) -> dict[str, Any]:
    """Read the state file, with a place for each kind of entry."""
    empty: dict[str, Any] = {WAITING: {}, APPROVALS: {}}
    held = read(STATE_FILE)
    if held is None:
        return empty
    try:
        state: dict[str, Any] = empty | json.loads(held)
    except (ValueError, TypeError, RecursionError) as error:
        raise _damaged() from error
    if not all(isinstance(state[kind], dict) for kind in empty):
        raise _damaged()
    return state


def _write_state(folder: Path, state: dict[str, Any]) -> None:
    """Replace the state file in one move, so a cut-off write can't damage it."""
    draft = folder / f"{STATE_FILE}.new"
    draft.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    draft.replace(folder / STATE_FILE)


def _damaged() -> ApprovalError:
    """Explain why nothing in the state file can be used."""
    return ApprovalError(
        f"{STATE_FILE} is damaged, so no yes in it counts. "
        "Put back its last good version from git, or delete it and ask again."
    )


def _list(names: list[str]) -> str:
    """Write names the way a person would."""
    return " and ".join(names)
