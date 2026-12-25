"""Link issues to an epic, in order, with a checklist where that's all there is."""

import argparse
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from http import HTTPStatus
from typing import Any

from goblin.github.client import Client, GitHubError, HelperError
from goblin.github.commands import add_command, number
from goblin.github.issues import describe, edit_issue, read_issue
from goblin.github.pages import read_all

SUB_ISSUES, CHECKLIST = "sub-issues", "checklist"
# A line in an epic's text that is a box and an issue, like "- [ ] #12".
ITEM = re.compile(r"\s*[-*] \[[ xX]\] #(\d+)\b")
LINE_END = re.compile(r"(\r?\n)")


class WrongOrderError(HelperError):
    """The new order doesn't name the epic's issues, each of them once."""

    def __init__(self, epic: int, now: list[int], wanted: list[int]) -> None:
        """Say which numbers are wrong."""
        problems = (
            ("Left out", set(now) - set(wanted)),
            ("Not in the epic", set(wanted) - set(now)),
            ("Named twice", {n for n in wanted if wanted.count(n) > 1}),
        )
        listed = " ".join(
            f"{problem}: {', '.join(f'#{n}' for n in sorted(found))}."
            for problem, found in problems
            if found
        )
        super().__init__(f"Name each issue of epic #{epic} once. {listed}")


class NotListedYetError(HelperError):
    """GitHub took a new child, and its list doesn't show it."""

    def __init__(self, epic: int, absent: list[int]) -> None:
        """Say which ones, and that it's safe to try again."""
        named = ", ".join(f"#{child}" for child in absent)
        super().__init__(
            f"GitHub doesn't list {named} in epic #{epic} yet. Run this again."
        )


@dataclass(frozen=True)
class Epic:
    """An epic, and the issues that belong to it, as GitHub sent them."""

    client: Client
    repo: str
    issue: Any
    children: list[Any]
    kept_as: str

    @property
    def path(self) -> str:
        """Return where GitHub keeps the epic's sub-issues."""
        return f"/repos/{self.repo}/issues/{self.issue['number']}/sub_issues"

    @property
    def numbers(self) -> list[int]:
        """Return the children's numbers, in order."""
        return [child["number"] for child in self.children]

    def report(self) -> dict[str, Any]:
        """Describe the epic for a script to read."""
        return {
            "epic": self.issue["number"],
            "kept_as": self.kept_as,
            "children": [describe(child) for child in self.children],
        }


def read_epic(client: Client, repo: str, wanted: int) -> Epic:
    """Read an epic and its children, from its text if GitHub has no sub-issues."""
    # Read first. After this, a 404 can only mean there are no sub-issues here.
    issue = read_issue(client, repo, wanted)
    try:
        children = read_all(client, f"/repos/{repo}/issues/{wanted}/sub_issues")
    except GitHubError as error:
        if error.status != HTTPStatus.NOT_FOUND:
            raise
        listed = [read_issue(client, repo, child) for child in _listed(issue["body"])]
        return Epic(client, repo, issue, listed, CHECKLIST)
    return Epic(client, repo, issue, children, SUB_ISSUES)


def add_children(client: Client, repo: str, wanted: int, new: list[int]) -> Epic:
    """Link issues to an epic, after the ones it has. A linked one stays put.

    Raises:
        NotAnIssueError: One of them is a pull request. Nothing was linked.
        NotListedYetError: GitHub is slow to show a new one.
    """
    epic = read_epic(client, repo, wanted)
    # Read them all before the first change, so a wrong number changes nothing.
    missing = [
        read_issue(client, repo, child)
        for child in dict.fromkeys(new)
        if child not in epic.numbers
    ]
    if not missing:
        return epic
    if epic.kept_as == CHECKLIST:
        _write(epic, _with_items(epic.issue["body"], missing))
        return replace(epic, children=epic.children + missing)
    return _link(epic, missing)


def order_children(client: Client, repo: str, wanted: int, order: list[int]) -> Epic:
    """Put an epic's children in this order.

    Raises:
        WrongOrderError: The order leaves one out, or names one that isn't there.
    """
    epic = read_epic(client, repo, wanted)
    if sorted(order) != sorted(epic.numbers):
        raise WrongOrderError(wanted, epic.numbers, order)
    return _sort(epic, order)


def _link(epic: Epic, missing: list[Any]) -> Epic:
    """Link issues as sub-issues, and make sure they come last."""
    for child in missing:
        epic.client.request("POST", epic.path, {"sub_issue_id": child["id"]})
    wanted = epic.issue["number"]
    after = read_epic(epic.client, epic.repo, wanted)
    added = [child["number"] for child in missing]
    if absent := [child for child in added if child not in after.numbers]:
        raise NotListedYetError(wanted, absent)
    # GitHub doesn't promise where a new one goes, and somebody else may have
    # added or unlinked one meanwhile.
    order = [child for child in epic.numbers if child in after.numbers] + added
    return _sort(after, order + [n for n in after.numbers if n not in order])


def _sort(epic: Epic, order: list[int]) -> Epic:
    """Move only the children that are out of place."""
    by_number = {child["number"]: child for child in epic.children}
    if epic.numbers != order and epic.kept_as == CHECKLIST:
        _write(epic, _with_order(epic.issue["body"], order))
    elif epic.numbers != order:
        now = epic.numbers
        for place, child in enumerate(order):
            if now[place] == child:
                continue
            beside = (
                {"after_id": by_number[order[place - 1]]["id"]}
                if place
                else {"before_id": by_number[now[0]]["id"]}
            )
            move = {"sub_issue_id": by_number[child]["id"]} | beside
            epic.client.request("PATCH", f"{epic.path}/priority", move)
            now.remove(child)
            now.insert(place, child)
    return replace(epic, children=[by_number[child] for child in order])


def _write(epic: Epic, text: str) -> None:
    """Change the epic's text."""
    edit_issue(epic.client, epic.repo, epic.issue["number"], {"body": text})


def _lines(text: str | None) -> list[str]:
    """Split a text into its lines, with the line ends as parts of their own.

    GitHub's web editor ends a line another way than a script does, and joining
    the parts again must give the same text.
    """
    return LINE_END.split(text or "")


def _listed(text: str | None) -> list[int]:
    """Return the issues in a checklist, each of them once."""
    found = map(ITEM.match, _lines(text))
    return list(dict.fromkeys(int(item[1]) for item in found if item))


def _with_items(text: str | None, new: Iterable[Any]) -> str:
    """Add issues after the last one in the list, or in a list of their own."""
    items = [
        f"- [{'x' if child['state'] == 'closed' else ' '}] #{child['number']}"
        for child in new
    ]
    lines = _lines(text)
    line_end = lines[1] if len(lines) > 1 else "\n"
    places = [place for place, line in enumerate(lines) if ITEM.match(line)]
    if places:
        last = places[-1]
        lines[last] = line_end.join([lines[last], *items])
        return "".join(lines)
    if text:
        # One empty line above the new list.
        lines.append(line_end if text.endswith(line_end) else line_end * 2)
    return "".join(lines) + line_end.join(["## Issues", "", *items])


def _with_order(text: str, order: list[int]) -> str:
    """Move the lines of a checklist among the places it already has.

    An issue that's listed twice keeps both lines, one after the other.
    """
    lines = _lines(text)
    items = {
        place: int(item[1])
        for place, line in enumerate(lines)
        if (item := ITEM.match(line))
    }
    by_place = sorted(items, key=lambda place: order.index(items[place]))
    moved = [lines[place] for place in by_place]
    for place, line in zip(items, moved, strict=True):
        lines[place] = line
    return "".join(lines)


def _run_list(client: Client, options: argparse.Namespace) -> Any:
    return read_epic(client, options.repo, options.epic).report()


def _run_add(client: Client, options: argparse.Namespace) -> Any:
    return add_children(client, options.repo, options.epic, options.issues).report()


def _run_order(client: Client, options: argparse.Namespace) -> Any:
    return order_children(client, options.repo, options.epic, options.issues).report()


def add_epic_commands(parser: argparse.ArgumentParser) -> None:
    """Describe the commands that work on an epic's issues."""
    commands = parser.add_subparsers(required=True)
    add_command(
        commands, "list", _run_list, "list an epic's issues, in order"
    ).add_argument("epic", type=number)
    for name, run, about in (
        ("add", _run_add, "link issues to an epic, after the ones it has"),
        ("order", _run_order, "put an epic's issues in this order"),
    ):
        command = add_command(commands, name, run, about)
        command.add_argument("epic", type=number)
        command.add_argument("issues", type=number, nargs="+")
