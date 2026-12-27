"""Tell the merge gate which risky changes the person said yes to.

They read each one before their yes to the epic. RISKS.md holds the same lines, and
the gate reads it from the main branch, where no pull request can edit it. So the
yes covers those kinds of change, each in its own issue and nowhere else.
"""

import re
from collections.abc import Collection, Iterator
from http import HTTPStatus
from typing import Any, NamedTuple

from goblin.approvals.source import ApprovalError
from goblin.approvals.store import Reader, check_from, steps_with_a_yes
from goblin.epic.data import ISSUE_ID, KINDS
from goblin.epic.preview import NOTHING, RISKS_FILE
from goblin.github.client import Client, GitHubError
from goblin.github.issues import MARKER, is_trusted
from goblin.state.look import PLANNING_FOLDER, bytes_on_github

EPIC = "epic"
DELETING = "deleting data"
# After one of these, the app may hold real people's data. The last two belong to an
# app that somebody else began.
IN_USE = frozenset({"launch", "leaks", "refactor"})
LAUNCHED = "LAUNCH.md"

LINE = re.compile(
    rf"- \*\*Issue (?P<issue>{ISSUE_ID.pattern}) \((?P<kinds>[^)]+)\):\*\* "
    r"\S.* At worst: \S.* Undo: \S.*"
)
MARKED = re.compile(MARKER.format(rf"(?P<issue>{ISSUE_ID.pattern})"))
DAMAGED = f"{RISKS_FILE} isn't the way the goblin writes it, so nothing on it counts."


class Closing(NamedTuple):
    """What a change closes, next to every issue in the repo, open and closed."""

    numbers: Collection[int]
    filed: list[Any]


def agreed_kinds(
    client: Client, repo: str, closing: Closing, held: str | None
) -> frozenset[str]:
    """Return the kinds of risk that the yes to the epic covers in these issues.

    Deleting data is left out once real people may use the app. Then the person is
    asked each time, whatever the list says.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        closing: The issues that a change closes.
        held: The person's message, which the caller read in chat.

    Raises:
        ApprovalError: There's no yes to go by.
        GitHubError: GitHub failed.
    """
    read = read_main(client, repo)
    page = check_from(read, EPIC, held, (RISKS_FILE,))[RISKS_FILE]
    listed = list(read_list(page.decode(errors="replace")))
    first = _numbers(closing.filed)
    names = {name for name, number in first.items() if number in closing.numbers}
    kinds = {kind for issue, found in listed if issue in names for kind in found}
    if IN_USE & steps_with_a_yes(read) or read(LAUNCHED) is not None:
        kinds.discard(DELETING)
    return frozenset(kinds)


def closes_planned(closing: Closing) -> bool:
    """Say whether a change closes an issue that the plan filed."""
    return any(each in closing.numbers for each in _numbers(closing.filed).values())


def read_list(page: str) -> Iterator[tuple[str, list[str]]]:
    """Yield the issue and the kinds of risk in each line of the list.

    Raises:
        ApprovalError: A line says less than the person has to know, or there's none.
    """
    lines = page.splitlines()
    risks = [line for line in lines if line.startswith("- ")]
    if not risks and NOTHING not in lines:
        raise ApprovalError(DAMAGED)
    for line in risks:
        found = LINE.fullmatch(line)
        kinds = found["kinds"].split(", ") if found else []
        if not found or not {*kinds} <= {*KINDS}:
            raise ApprovalError(DAMAGED)
        yield found["issue"], kinds


def read_main(client: Client, repo: str) -> Reader:
    """Return a way to read the plan's files on the main branch.

    Each file is read as main has it at that moment. If main moves halfway, the
    fingerprints don't fit together and the change waits. If main moves after the
    answer, that answer still goes by the plan as it was when the gate read it.
    """

    def read(name: str) -> bytes | None:
        address = f"/repos/{repo}/contents/{PLANNING_FOLDER}/{name}"
        try:
            return bytes_on_github(client, address)
        except GitHubError as error:
            if error.status == HTTPStatus.NOT_FOUND:
                return None
            raise

    return read


def _numbers(filed: list[Any]) -> dict[str, int]:
    """Return the number of the one issue that stands for each ID in the plan.

    That's the first one that carries its hidden line, as when they were filed. So a
    copy of the line in another issue lends it nothing, and once the real issue is
    done, its yes is used up.
    """
    first: dict[str, int] = {}
    for issue in filter(is_trusted, filed):
        lines = (issue.get("body") or "").splitlines()
        marks = [found["issue"] for found in map(MARKED.fullmatch, lines) if found]
        for name in marks[:1]:
            first.setdefault(name, int(issue["number"]))
    return first
