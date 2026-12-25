"""Take a yes for any app from one chat, tied to what the person was shown.

`approvals.py ask` leaves an entry in the app's state file when something is shown.
Once that's on the main branch, any chat can list it and pass on the answer.
"""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from goblin.approvals.source import Yes
from goblin.approvals.store import COVERS, FILE_NAME, WAITING, fingerprint, record
from goblin.github.client import Client, HelperError, pick
from goblin.github.repo import NAME, look_at_repo
from goblin.state.github_state import STATE_FILE
from goblin.state.look import PLANNING_FOLDER
from goblin.status.files import read_file, save_file

STATE = f"{PLANNING_FOLDER}/{STATE_FILE}"


class DamagedStateError(HelperError):
    """The state file doesn't hold what it should."""

    def __init__(self, repo: str) -> None:
        """Say that nothing in it can be shown."""
        super().__init__(
            f"{STATE_FILE} in {repo} is damaged, so nothing in it can be shown. "
            "Put back its last good version from git, or show the work and ask again."
        )


class WhichOneError(HelperError):
    """A short yes could mean more than one thing."""

    def __init__(self, items: Iterable["Item"]) -> None:
        """Name everything that waits."""
        names = "; ".join(f"{item.repo}, {item.step}" for item in items)
        super().__init__(
            f"More than one thing waits for a yes: {names}. Ask which one they mean. "
            "If their message already named this one, run this again with --named."
        )


class NotWaitingError(HelperError):
    """What was shown is gone, answered or different by now."""

    def __init__(self, code: str) -> None:
        """Say what to do about it."""
        super().__init__(
            f"{code} isn't waiting any more. It was answered, or it changed after it "
            "was shown. List what waits, show it and ask again."
        )


@dataclass(frozen=True)
class Item:
    """One thing that waits for a yes, as it is on the main branch."""

    repo: str
    step: str
    commit: str
    shown: dict[str, str]
    held: dict[str, bytes] = field(repr=False)

    @property
    def is_current(self) -> bool:
        """Say whether every file is still the version that was shown."""
        now = {name: fingerprint(held) for name, held in self.held.items()}
        return now == self.shown

    @property
    def code(self) -> str:
        """Name this item and this version of it, so a yes can't cover another."""
        whole = json.dumps([self.repo, self.step, self.shown], sort_keys=True)
        digest = hashlib.sha256(whole.encode()).hexdigest()
        return f"{self.repo}:{self.step}:{digest[:12]}"

    def as_dict(self) -> dict[str, Any]:
        """Return what the person needs to see before they answer."""
        top = f"https://github.com/{self.repo}/blob/{self.commit}/{PLANNING_FOLDER}"
        files = {name: f"{top}/{name}" for name in sorted(self.shown)}
        return {
            "repo": self.repo,
            "step": self.step,
            "files": files,
            "code": self.code,
        }


def list_waiting(client: Client, repos: Iterable[str]) -> dict[str, Any]:
    """Return what waits for a yes in each app, and what has to be shown again."""
    items: list[Item] = []
    unreadable = []
    for repo in repos:
        try:
            items += _waiting_in(client, repo)
        except HelperError as error:
            unreadable.append({"repo": repo, "why": str(error)})
    return {
        "waiting": [item.as_dict() for item in items if item.is_current],
        "ask_again": [
            {"repo": item.repo, "step": item.step}
            for item in items
            if not item.is_current
        ],
        "unreadable": unreadable,
    }


def approve(client: Client, code: str, yes: Yes, others: Iterable[str]) -> str:
    """Store a yes in the app it belongs to.

    Args:
        client: Sends the requests.
        code: What was shown, as list_waiting named it.
        yes: The person's message.
        others: The apps that a short yes could mean as well. None when the person
            named the one they meant.

    Returns:
        What the yes covers.

    Raises:
        NotWaitingError: It isn't there any more, or it changed.
        WhichOneError: Something else waits too.
        ApprovalError: The state file is damaged.
        HelperError: GitHub failed, or an app can't be read.
    """
    item = _find(client, code)
    rest: list[Item] = []
    for other in others:
        rest += _waiting_in(client, other)
    if also := [each for each in rest if each.is_current and each.code != code]:
        raise WhichOneError([item, *also])
    _store(client, item, yes)
    return (
        f"The {item.step} yes for {item.repo} covers {', '.join(sorted(item.shown))}."
    )


def _find(client: Client, code: str) -> Item:
    """Return what was shown under a code, if it still waits unchanged."""
    repo = code.partition(":")[0]
    # The rest is safe to ignore here, because the whole code has to match.
    items = _waiting_in(client, repo) if NAME.fullmatch(repo) else []
    for item in items:
        if item.is_current and item.code == code:
            return item
    raise NotWaitingError(code)


def _waiting_in(client: Client, repo: str) -> list[Item]:
    """Read what waits for a yes in one app, all from one commit.

    Raises:
        OutOfReachError: There is no such repo, or no access to it.
        DamagedStateError: The state file can't be understood.
        GitHubError: GitHub failed.
    """
    if look_at_repo(client, repo)["empty"]:
        return []
    found = client.request("GET", f"/repos/{repo}/commits/HEAD")
    commit = pick(found, "sha")["sha"]
    state = read_file(client, repo, STATE, commit)
    if state is None:
        return []
    entries = _understand(state[0])
    if entries is None:
        raise DamagedStateError(repo)
    return [
        Item(repo, step, commit, shown, _read_files(client, repo, commit, shown))
        for step, shown in sorted(entries.items())
    ]


def _understand(state: bytes) -> dict[str, dict[str, str]] | None:
    """Return each step that waits and what was shown, or None when it's damaged.

    Anyone who can change the repo can write here, and the names become addresses.
    """
    try:
        waiting = json.loads(state).get(WAITING, {})
        entries = {step: dict(entry["files"]) for step, entry in waiting.items()}
        names = list(chain.from_iterable(entries.values()))
        is_sound = all(map(FILE_NAME.fullmatch, names)) and entries.keys() <= {*COVERS}
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return None
    return entries if is_sound and all(entries.values()) else None


def _read_files(
    client: Client, repo: str, commit: str, names: Iterable[str]
) -> dict[str, bytes]:
    """Return what each file holds in one commit, without those that are gone."""
    found = {
        name: read_file(client, repo, f"{PLANNING_FOLDER}/{name}", commit)
        for name in names
    }
    return {name: file[0] for name, file in found.items() if file}


def _store(client: Client, item: Item, yes: Yes) -> None:
    """Record the yes the way a clone would, and save it on the main branch."""
    state = read_file(client, item.repo, STATE)
    if state is None:
        raise NotWaitingError(item.code)
    held, version = state
    with TemporaryDirectory() as made:
        folder = Path(made) / PLANNING_FOLDER
        for name, words in (item.held | {STATE_FILE: held}).items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(words)
        record(Path(made), item.step, yes)
        recorded = (folder / STATE_FILE).read_bytes()
    why = f"docs: record the {item.step} yes"
    save_file(client, item.repo, STATE, recorded, version, why)
