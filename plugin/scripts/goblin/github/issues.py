"""Create and change issues and labels, and never file the same issue twice."""

import argparse
import re
from http import HTTPStatus
from typing import Any
from urllib.parse import quote as escape

from goblin.github.client import Client, GitHubError, HelperError, pick
from goblin.github.commands import (
    add_body,
    add_command,
    add_edit,
    named_changes,
    number,
)
from goblin.github.pages import read_all

MARKER = "<!-- goblin:{} -->"
# Anyone can open an issue on a public repo and copy a marker into it.
TRUSTED = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
WRONG_MARKER = "use letters, digits, dots and dashes in a marker"
WRONG_COLOR = "write the color as six hex digits, like 0e8a16"


class NotAnIssueError(HelperError):
    """GitHub counts pull requests as issues, and this is one of those."""

    def __init__(self, wanted: int) -> None:
        """Say which number was meant."""
        super().__init__(f"#{wanted} is a pull request, not an issue.")


def is_trusted(written: Any) -> bool:
    """Say whether a bot, or someone who works on the repo, wrote something."""
    is_bot = (written.get("user") or {}).get("type") == "Bot"
    return is_bot or written.get("author_association") in TRUSTED


def describe(found: Any) -> dict[str, Any]:
    """Pick the useful parts of an issue."""
    parts = pick(found, "number", "title", "state", "labels", "html_url")
    return {
        "number": parts["number"],
        "title": parts["title"],
        "state": parts["state"],
        "labels": [label["name"] for label in parts["labels"]],
        "url": parts["html_url"],
    }


def list_issues(client: Client, repo: str) -> list[Any]:
    """Return every issue in a repo, open and closed, as GitHub sent them.

    Asking for the open ones alone could lose one: when an issue closes while
    the list is read, the ones after it move up a place.

    Raises:
        GitHubError: An item in the list has no number.
    """
    path = f"/repos/{repo}/issues"
    found = read_all(client, path, state="all", sort="created", direction="asc")
    # Sort first: pick also makes sure that each item can be looked into.
    in_order = sorted(found, key=lambda item: int(pick(item, "number")["number"]))
    return [item for item in in_order if "pull_request" not in item]


def read_issue(client: Client, repo: str, wanted: int) -> Any:
    """Return one issue as GitHub sent it.

    Raises:
        NotAnIssueError: The number belongs to a pull request.
    """
    found = client.request("GET", f"/repos/{repo}/issues/{wanted}")
    if "pull_request" in found:
        raise NotAnIssueError(wanted)
    return found


def find_marked(client: Client, repo: str, marker: str) -> Any:
    """Return the first issue that carries a marker, or None.

    A marker counts only in an issue written by a bot or by someone who works
    on the repo, so a stranger can't stop an issue from being filed.
    """
    line = MARKER.format(marker)
    for issue in list_issues(client, repo):
        if is_trusted(issue) and line in (issue.get("body") or "").splitlines():
            return issue
    return None


def create_issue(
    client: Client,
    repo: str,
    content: dict[str, Any],
    marker: str | None = None,
) -> dict[str, Any]:
    """File an issue, or return the one that already carries its marker.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        content: The issue's title, body and labels.
        marker: A hidden name that stays with the issue when its title changes.
    """
    if marker:
        if existing := find_marked(client, repo, marker):
            return describe(existing) | {"created": False}
        content = content | {"body": f"{MARKER.format(marker)}\n{content['body']}"}
    created = client.request("POST", f"/repos/{repo}/issues", content)
    return describe(created) | {"created": True}


def edit_issue(
    client: Client, repo: str, wanted: int, changes: dict[str, Any]
) -> dict[str, Any]:
    """Change parts of an issue, and leave a pull request alone."""
    read_issue(client, repo, wanted)
    return _change(client, repo, wanted, changes)


def _change(
    client: Client, repo: str, wanted: int, changes: dict[str, Any]
) -> dict[str, Any]:
    """Change an issue that was read already, so it's known to be one."""
    changed = client.request("PATCH", f"/repos/{repo}/issues/{wanted}", changes)
    return describe(changed)


def add_comment(client: Client, repo: str, wanted: int, body: str) -> dict[str, Any]:
    """Comment on an issue or on a pull request."""
    path = f"/repos/{repo}/issues/{wanted}/comments"
    made = pick(client.request("POST", path, {"body": body}), "id", "html_url")
    return {"id": made["id"], "url": made["html_url"]}


def ensure_label(client: Client, repo: str, label: dict[str, str]) -> dict[str, Any]:
    """Create a label if it's missing, and leave one that's there as it is."""
    try:
        address = f"/repos/{repo}/labels/{escape(label['name'], safe='')}"
        found, created = client.request("GET", address), False
    except GitHubError as error:
        if error.status != HTTPStatus.NOT_FOUND:
            raise
        found, created = client.request("POST", f"/repos/{repo}/labels", label), True
    return pick(found, "name", "color") | {"created": created}


def _new_labels(issue: Any, options: argparse.Namespace) -> list[str]:
    """Work out an issue's labels after a change. GitHub ignores their case."""
    dropped = {name.lower() for name in options.remove_label}
    names = describe(issue)["labels"] + options.add_label
    kept = {name.lower(): name for name in names if name.lower() not in dropped}
    return list(kept.values())


def _run_create(client: Client, options: argparse.Namespace) -> Any:
    content = {
        "title": options.title,
        "body": options.body,
        "labels": options.label,
    }
    return create_issue(client, options.repo, content, options.marker)


def _run_read(client: Client, options: argparse.Namespace) -> Any:
    issue = read_issue(client, options.repo, options.number)
    author = (issue.get("user") or {}).get("login")
    return describe(issue) | {"author": author, "body": issue.get("body") or ""}


def _run_list(client: Client, options: argparse.Namespace) -> Any:
    wanted = {name.lower() for name in options.label}
    found = map(describe, list_issues(client, options.repo))
    return [
        issue
        for issue in found
        if options.state in (issue["state"], "all")
        and wanted <= {name.lower() for name in issue["labels"]}
    ]


def _run_edit(client: Client, options: argparse.Namespace) -> Any:
    relabel = options.add_label or options.remove_label
    changes = named_changes(options, labels=relabel or None)
    issue = read_issue(client, options.repo, options.number)
    if relabel:
        changes["labels"] = _new_labels(issue, options)
    return _change(client, options.repo, options.number, changes)


def _run_comment(client: Client, options: argparse.Namespace) -> Any:
    return add_comment(client, options.repo, options.number, options.body)


def _run_close(client: Client, options: argparse.Namespace) -> Any:
    changes = {"state": "closed", "state_reason": options.reason}
    return edit_issue(client, options.repo, options.number, changes)


def _run_label(client: Client, options: argparse.Namespace) -> Any:
    label = {
        "name": options.name,
        "color": options.color,
        "description": options.description,
    }
    return ensure_label(client, options.repo, label)


def _marker(text: str) -> str:
    """Accept a marker that can't close the hidden comment around it."""
    if not re.fullmatch(r"[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*", text):
        raise argparse.ArgumentTypeError(WRONG_MARKER)
    return text


def _color(text: str) -> str:
    """Accept a color with or without the # that GitHub refuses."""
    color = text.removeprefix("#").lower()
    if not re.fullmatch(r"[0-9a-f]{6}", color):
        raise argparse.ArgumentTypeError(WRONG_COLOR)
    return color


def add_issue_commands(parser: argparse.ArgumentParser) -> None:
    """Describe the commands that work on issues."""
    commands = parser.add_subparsers(required=True)

    create = add_command(commands, "create", _run_create, "file an issue")
    create.add_argument("--title", required=True)
    add_body(create, required=True)
    create.add_argument("--label", action="append", default=[])
    create.add_argument("--marker", type=_marker, help="file it once under this name")

    add_command(commands, "read", _run_read, "read an issue").add_argument(
        "number", type=number
    )

    listing = add_command(commands, "list", _run_list, "list issues")
    listing.add_argument("--state", choices=("open", "closed", "all"), default="open")
    listing.add_argument("--label", action="append", default=[])

    edit = add_edit(commands, _run_edit, "change an issue")
    edit.add_argument("--add-label", action="append", default=[])
    edit.add_argument("--remove-label", action="append", default=[])

    comment = add_command(
        commands, "comment", _run_comment, "comment on an issue or pull request"
    )
    comment.add_argument("number", type=number)
    add_body(comment, required=True)

    close = add_command(commands, "close", _run_close, "close an issue")
    close.add_argument("number", type=number)
    close.add_argument(
        "--reason", choices=("completed", "not_planned"), default="completed"
    )


def add_label_commands(parser: argparse.ArgumentParser) -> None:
    """Describe the commands that work on labels."""
    commands = parser.add_subparsers(required=True)
    ensure = add_command(commands, "ensure", _run_label, "create a missing label")
    ensure.add_argument("name")
    ensure.add_argument("--color", required=True, type=_color, help="like 0e8a16")
    ensure.add_argument("--description", default="")
