"""Read the epic's yes from a repo's main branch, where no pull request can edit it."""

import re
from collections.abc import Iterable
from http import HTTPStatus

from goblin.approvals.risks import RISKS_FILE, agreed_kinds, read_risks
from goblin.approvals.store import Reader, check_with, steps_with_a_yes
from goblin.github.client import Client, GitHubError
from goblin.github.issues import MARKER, read_issue
from goblin.state.look import PLANNING_FOLDER, bytes_on_github

MARKED = re.compile(MARKER.format(r"([A-Za-z0-9.-]+)"))
# After one of these, real people may have data in the app.
IN_USE = frozenset({"launch", "leaks", "refactor"})
LAUNCH_FILE = "LAUNCH.md"


def risks_agreed_to(
    client: Client, repo: str, issues: Iterable[int], held: str | None
) -> frozenset[str]:
    """Return the kinds of risk that the person said yes to in these issues.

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
    risks = read_risks(check_with(read, "epic", held)[RISKS_FILE])
    in_use = bool(IN_USE & steps_with_a_yes(read)) or read(LAUNCH_FILE) is not None
    names = {name for number in issues for name in _names(client, repo, number)}
    return agreed_kinds(risks, names, in_use)


def read_main(client: Client, repo: str) -> Reader:
    """Return a way to read planning files on the default branch."""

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
    """Return the names a list can use for an issue: its number and its marker."""
    body = read_issue(client, repo, number).get("body") or ""
    return [f"#{number}", *MARKED.findall(body)[:1]]
