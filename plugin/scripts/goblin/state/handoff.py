"""Write what a thread leaves behind for the next one, and check it on arrival.

An app is built one thread at a time, so it has one note. The newest replaces the
one before, and git keeps the old ones. A note can be old, wrong or written by
anybody, so the next thread reads it as claims and compares them with GitHub.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from http import HTTPStatus
from pathlib import Path
from typing import Any

from goblin.github.client import Client, GitHubError, pick
from goblin.github.issues import MARKER, is_trusted
from goblin.github.pages import find_first
from goblin.safety.quote import show_hidden
from goblin.safety.secrets import find_secrets
from goblin.safety.trusted_read import NotOnMainError, read_from_main
from goblin.state.github_state import DROPPED
from goblin.state.look import PLANNING_FOLDER

HANDOFF_FILE = "HANDOFF.md"
TITLE = "# Handoff note"
LISTS = ("done", "open", "tried")
NEXT = "next"
# The hidden line that starts a note under an epic.
COMMENT = MARKER.format("handoff")
MOST_LINES = 10
LONGEST_LINE = 300
NOTHING = "Nothing."

# A repo can be public, and a note needs no way to reach a real person. These two
# belong to nobody: the names kept for examples, and git's own, before a path.
MADE_UP = r"(?:[\w-]+\.)*example\.(?:com|net|org)(?![\w-]|\.\w)"
EMAIL = re.compile(rf"\b(?!git@[\w.-]+[:/]\w)[\w.+-]+@(?!{MADE_UP})[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(
    r"(?<![\w+])(?:\+\d(?:[ ().-]{0,2}\d){7,14}"
    r"|\(\d{3}\) ?\d{3}[ .-]\d{4}"
    r"|\d{3}([ .-])\d{3}\1\d{4})(?!\w)"
)
PRIVATE = (("an email address", EMAIL), ("a phone number", PHONE))

# An issue or a pull request, by its number. #12 in a web address isn't one.
NAMED = re.compile(r"(?<![\w/&#])#([1-9]\d{0,9})\b")
# Each one costs a request, and anybody's note can hold any number of them.
MOST_CHECKED = 30
GONE = frozenset({HTTPStatus.NOT_FOUND, HTTPStatus.GONE})

FIELDS = 'A note has "done", "open" and "tried" as lists, "next" as text, and no more.'


class HandoffError(Exception):
    """The note can't be kept as it is. Nothing was changed."""


@dataclass(frozen=True)
class Note:
    """What one thread tells the next, each point on a line of its own."""

    done: tuple[str, ...]
    open: tuple[str, ...]
    tried: tuple[str, ...]
    next: str


def read_note(given: Any) -> Note:
    """Check the note that Claude drafted.

    Raises:
        HandoffError: A part is missing or too long, or holds what has to stay out.
    """
    if not isinstance(given, dict) or given.keys() != {*LISTS, NEXT}:
        raise HandoffError(FIELDS)
    done, still_open, tried = (_read_list(name, given[name]) for name in LISTS)
    return Note(done, still_open, tried, _read_line("The next act", given[NEXT]))


def write_page(note: Note) -> str:
    """Return the note as a page that a person can read too."""
    parts = [TITLE]
    for name in LISTS:
        lines = [f"- {line}" for line in getattr(note, name)] or [NOTHING]
        parts.append(f"## {name.capitalize()}\n\n" + "\n".join(lines))
    parts.append(f"## {NEXT.capitalize()}\n\n{note.next}")
    return "\n\n".join(parts) + "\n"


def save_note(app: Path, note: Note) -> Path:
    """Put the note beside the app's plan, in place of the last one.

    Raises:
        HandoffError: It would end up in the wrong place.
        OSError: It can't be written.
    """
    path = _place(app)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Replacing it in one move means a cut-off write can't damage the last note.
    draft = path.with_name(f"{HANDOFF_FILE}.new")
    draft.unlink(missing_ok=True)
    with draft.open("xb") as file:
        file.write(write_page(note).encode())
    draft.replace(path)
    return path


class Stand(Enum):
    """How far an issue or a pull request is."""

    OPEN = "open"
    DONE = "done"
    LEFT = "left undone"


def find_note(app: Path) -> str | None:
    """Return the note in a folder, or None when there isn't one.

    Raises:
        HandoffError: The folder isn't there, or a link leads out of it.
        OSError: The note can't be read.
    """
    path = _path(app)
    if not path.is_file():
        return None
    return path.read_bytes().decode("utf-8", errors="replace")


def find_note_on_github(client: Client, repo: str) -> tuple[str, str] | None:
    """Return the newest note in a repo and its place, or None when there isn't one.

    A plan leaves its note on the main branch, and a thread that builds leaves it under
    its epic.

    Raises:
        OutOfReachError: There is no such repo, or no access to it.
        GitHubError: GitHub failed.
        IncompleteListError: Part of the comments is missing.
    """
    path = f"{PLANNING_FOLDER}/{HANDOFF_FILE}"
    try:
        on_main = read_from_main(client, repo, path)
    except NotOnMainError:
        on_main = None
    date = None if on_main is None else _date(client, repo, path)
    comment = _find_comment(client, repo, date)
    if comment:
        epic = comment["issue_url"].rpartition("/")[-1]
        text = comment["body"].removeprefix(COMMENT).lstrip()
        return text, f"the handoff note on #{epic} in {repo}"
    return None if on_main is None else (on_main, f"{HANDOFF_FILE} in {repo}")


def _find_comment(
    client: Client, repo: str, after: str | None
) -> dict[str, Any] | None:
    """Return the newest note under an issue, if it's newer than a time."""
    newest_first = {"sort": "created", "direction": "desc"}
    # GitHub leaves out what nobody touched since then. An older comment that was
    # edited still comes along.
    since = {"since": after} if after else {}
    path = f"/repos/{repo}/issues/comments"
    comment = find_first(client, path, is_note, **newest_first, **since)
    if comment and after and _time(comment["created_at"]) <= _time(after):
        return None
    return comment


def is_note(comment: dict[str, Any]) -> bool:
    """Say whether a comment is a handoff note. A stranger's doesn't count."""
    return is_trusted(comment) and (comment["body"] or "").startswith(COMMENT)


def _time(written: str) -> datetime:
    """Read a time the way GitHub writes it."""
    return datetime.fromisoformat(written)


def _date(client: Client, repo: str, path: str) -> str:
    """Say when a file on the main branch changed last."""
    found = client.request("GET", f"/repos/{repo}/commits?path={path}&per_page=1")
    return str(found[0]["commit"]["committer"]["date"])


def compare(client: Client, repo: str, text: str) -> list[str]:
    """Say how each issue and pull request that a note names really stands.

    Raises:
        GitHubError: GitHub failed, so the note isn't checked.
    """
    claims = _read_claims(text)
    numbers = list(dict.fromkeys(number for _, number in claims))[:MOST_CHECKED]
    found = {number: _look_up(client, repo, number) for number in numbers}
    said = [_judge(part, number, found) for part, number in claims if number in found]
    if any(number not in found for _, number in claims):
        said.append(f"Only the first {MOST_CHECKED} numbers were checked.")
    return said


def _read_claims(text: str) -> list[tuple[str, int]]:
    """Return each number under Done, Open and Next, with the part that names it.

    What was tried says nothing about how a number stands.
    """
    part = ""
    claims: dict[tuple[str, int], None] = {}
    for line in text.splitlines():
        if line.startswith("## "):
            part = line[3:].strip().lower()
        elif part in ("done", "open", NEXT):
            claims.update({(part, int(each)): None for each in NAMED.findall(line)})
    return list(claims)


def _look_up(client: Client, repo: str, number: int) -> tuple[Stand, str] | None:
    """Return how a number stands and what it is, or None when nothing has it."""
    try:
        found = client.request("GET", f"/repos/{repo}/issues/{number}")
    except GitHubError as error:
        if error.status in GONE:
            return None
        raise
    is_open = pick(found, "state")["state"] == "open"
    if (pull := found.get("pull_request")) is None:
        if is_open:
            return Stand.OPEN, "an open issue"
        if found.get("state_reason") in DROPPED:
            return Stand.LEFT, "an issue that was closed without being done"
        return Stand.DONE, "a closed issue"
    if is_open:
        kind = "a draft pull request" if found.get("draft") else "an open pull request"
        return Stand.OPEN, kind
    if pull.get("merged_at"):
        return Stand.DONE, "a merged pull request"
    return Stand.LEFT, "a pull request that was closed without a merge"


def _judge(part: str, number: int, found: dict[int, tuple[Stand, str] | None]) -> str:
    """Hold one claim against what GitHub says."""
    names = f'"{part.capitalize()}" names #{number}'
    if (seen := found[number]) is None:
        return f"{names}, and there's no such issue or pull request here."
    stand, what = seen
    claimed = Stand.DONE if part == "done" else Stand.OPEN
    if stand is claimed:
        return f"{names}. It's {what}, so that fits."
    return f"{names}, but it isn't {claimed.value}. It's {what}."


def _path(app: Path) -> Path:
    """Return where an app's note is, or would be."""
    if not app.is_dir():
        raise HandoffError(f"{app} isn't a folder.")
    path = app / PLANNING_FOLDER / HANDOFF_FILE
    if path.resolve() != app.resolve() / PLANNING_FOLDER / HANDOFF_FILE:
        raise HandoffError(f"{path} is behind a link.")
    return path


def _place(app: Path) -> Path:
    """Return where a new note goes."""
    path = _path(app)
    # A plan can lie loose in its folder. A new docs/goblin would hide it.
    if not path.parent.is_dir() and any(
        (app / name).is_file() for name in ("IDEA.md", "DECISIONS.md")
    ):
        raise HandoffError(
            f"The plan lies loose in {app}. Move its files to {PLANNING_FOLDER} "
            "in there first."
        )
    return path


def _read_list(name: str, given: Any) -> tuple[str, ...]:
    """Read one part of the note."""
    if not isinstance(given, list):
        raise HandoffError(FIELDS)
    if len(given) > MOST_LINES:
        raise HandoffError(
            f'"{name}" has {len(given)} lines. Keep the {MOST_LINES} that the next '
            "thread needs most."
        )
    return tuple(
        _read_line(f'Line {number} of "{name}"', line)
        for number, line in enumerate(given, start=1)
    )


def _read_line(where: str, given: Any) -> str:
    """Return the words as one line, so they can't start a part of their own."""
    if not isinstance(given, str):
        raise HandoffError(FIELDS)
    line = " ".join(given.split())
    if not line:
        raise HandoffError(f"{where} is empty.")
    if len(line) > LONGEST_LINE:
        raise HandoffError(
            f"{where} has {len(line)} characters. Keep it under {LONGEST_LINE}."
        )
    # The value itself stays out of the message, because that gets printed.
    if kind := next(_what_stays_out(line), None):
        raise HandoffError(
            f"{where} holds {kind}. Leave it out, because others can read the note."
        )
    return line


def _what_stays_out(line: str) -> Iterator[str]:
    """Name each kind of thing in a line that a note never holds."""
    yield from (found.kind for found in find_secrets(line))
    yield from (kind for kind, shape in PRIVATE if shape.search(line))
    if show_hidden(line) != line:
        yield "a character that can't be seen"
