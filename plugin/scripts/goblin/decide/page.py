"""Change one part of DECISIONS.md and leave every other word in it alone.

A part stands between two marks, and the second holds its fingerprint. A part that
someone changed by hand no longer fits its fingerprint, so it isn't replaced.
"""

import hashlib
import json
import re
from pathlib import Path

from goblin.decide.sheet import DecisionsError
from goblin.state.look import PLANNING_FOLDER

TITLE = "# Decisions\n"
OPENING = "<!-- {}, written by decisions.py -->"
CLOSING = "<!-- end of {}, fingerprint {} -->"


def decisions_path(app: Path) -> Path:
    """Return where an app keeps its decisions."""
    return app / PLANNING_FOLDER / "DECISIONS.md"


def read_page(app: Path) -> str:
    """Return the decisions so far, with their line endings as they are."""
    page = decisions_path(app)
    return page.read_bytes().decode("utf-8") if page.exists() else TITLE


def write_data(held: object) -> str:
    """Return data as text that a person can read too."""
    return json.dumps(held, indent=2, ensure_ascii=False) + "\n"


def write_together(files: dict[Path, str]) -> None:
    """Write every file in full before the first one takes its place.

    A full disk then leaves the old ones as they were.
    """
    fresh = {path: path.with_name(f".{path.name}.new") for path in files}
    try:
        for path, text in files.items():
            fresh[path].write_bytes(text.encode())
        for path, new in fresh.items():
            new.replace(path)
    finally:
        for new in fresh.values():
            new.unlink(missing_ok=True)


def put_part(text: str, name: str, part: str) -> str:
    """Return the file with this part in it, in its old place if it had one.

    Raises:
        DecisionsError: The old part isn't as it was written.
    """
    opening = OPENING.format(name)
    fresh = f"{opening}\n\n{part}\n\n{CLOSING.format(name, _fingerprint(part))}"
    old = _find_part(text, name)
    if old is None:
        if opening in text:
            raise DecisionsError(_by_hand(name))
        ends = text[len(text.rstrip()) :].count("\n")
        gap = "\n" * max(0, 2 - ends)
        return f"{text}{gap}{fresh}\n"
    if _fingerprint(old[1]) != old[2]:
        raise DecisionsError(_by_hand(name))
    return text[: old.start()] + fresh + text[old.end() :]


def drop_part(text: str, name: str) -> str:
    """Return the file without this part, if it has one."""
    old = _find_part(text, name)
    return text[: old.start()] + text[old.end() :] if old else text


def _find_part(text: str, name: str) -> re.Match[str] | None:
    """Find a part between its marks. It holds the part and its fingerprint."""
    marks = CLOSING.format(re.escape(name), "([0-9a-f]+)")
    return re.search(
        rf"^{re.escape(OPENING.format(name))}\r?\n(.*?)\r?\n{marks}\r?$",
        text,
        re.DOTALL | re.MULTILINE,
    )


def _by_hand(name: str) -> str:
    """Say what to do about a part that someone changed."""
    return (
        f"The part of DECISIONS.md about {name} was changed by hand, so it wasn't "
        "replaced. Ask what that change should mean, move its words outside the "
        "part, delete the part with both of its marks and run this again."
    )


def _fingerprint(part: str) -> str:
    """Return a short name for these words that ignores how lines end."""
    plain = part.replace("\r\n", "\n").strip()
    return hashlib.sha256(plain.encode()).hexdigest()[:16]
