"""Tell the merge gate which risky changes the person said yes to.

They read each one before their yes to the epic. RISKS.md holds the same lines, and
the gate reads it from the main branch, where no pull request can edit it. So the
yes covers those changes in those issues, and never a whole kind of change.
"""

import re
from collections.abc import Iterable, Iterator
from http import HTTPStatus

from goblin.approvals.source import ApprovalError
from goblin.approvals.store import Reader, check_from, steps_with_a_yes
from goblin.epic.data import ISSUE_ID, KINDS
from goblin.epic.preview import NOTHING, RISKS_FILE
from goblin.github.client import Client, GitHubError
from goblin.github.issues import MARKER, read_issue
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


def agreed_kinds(
    client: Client, repo: str, issues: Iterable[int], held: str | None
) -> frozenset[str]:
    """Return the kinds of risk that the yes to the epic covers in these issues.

    Deleting data is left out once real people may use the app. Then the person is
    asked each time, whatever the list says.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        issues: The numbers of the issues that a change closes.
        held: The person's message, which the caller read in chat.

    Raises:
        ApprovalError: There's no yes to go by.
        GitHubError: GitHub failed.
    """
    read = read_main(client, repo)
    page = check_from(read, EPIC, held, (RISKS_FILE,))[RISKS_FILE]
    listed = list(read_list(page.decode(errors="replace")))
    names = {name for number in issues for name in _names(client, repo, number)}
    kinds = {kind for issue, found in listed if issue in names for kind in found}
    if IN_USE & steps_with_a_yes(read) or read(LAUNCHED) is not None:
        kinds.discard(DELETING)
    return frozenset(kinds)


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
    """Return a way to read the plan's files on the main branch."""

    def read(name: str) -> bytes | None:
        address = f"/repos/{repo}/contents/{PLANNING_FOLDER}/{name}"
        try:
            return bytes_on_github(client, address)
        except GitHubError as error:
            if error.status == HTTPStatus.NOT_FOUND:
                return None
            raise

    return read


def _names(client: Client, repo: str, number: int) -> list[str]:
    """Return the ID that an issue has in the plan, from its hidden line."""
    lines = (read_issue(client, repo, number).get("body") or "").splitlines()
    return [found["issue"] for line in lines if (found := MARKED.fullmatch(line))][:1]
