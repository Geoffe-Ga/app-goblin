"""File the epics on GitHub, once, however many times this runs.

Every issue carries its ID in a hidden line. A run looks for that line first, so
one that stopped halfway carries on where it was.
"""

import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

from goblin.approvals.store import check
from goblin.epic.data import EPIC_ID, ISSUE_ID, Epic, Issue
from goblin.epic.page import FROM, write_epic, write_issue
from goblin.epic.preview import covered
from goblin.github.client import Client, HelperError
from goblin.github.issues import (
    MARKER,
    create_issue,
    edit_issue,
    ensure_label,
    is_trusted,
    list_issues,
)
from goblin.github.subissues import add_children, order_children
from goblin.scope.choices import Scope
from goblin.spec.page import finish_page, is_as_made
from goblin.state.github_state import CLEAN_UP
from goblin.state.look import PLANNING_FOLDER, files_on_github
from goblin.state.planning_files import git_hash

MARKED = re.compile(MARKER.format(f"({EPIC_ID.pattern}|{ISSUE_ID.pattern})"))
# A picker passes over an epic itself, and finds nothing without the second label.
EPIC_LABEL, READY = "epic", "agent-ready"
# Whoever goes by priority then builds them in the order of their numbers.
PRIORITY = "P2"
SKELETON = "tracer-code"
LABELS = {
    EPIC_LABEL: ("5319e7", "Holds the issues of one part of the plan"),
    READY: ("0e8a16", "Says all that an agent needs to build it"),
    PRIORITY: ("fbca04", "Planned work, in the order of its number"),
    SKELETON: ("1d76db", "The thinnest path that works, which later issues fill in"),
}
EPIC_COLOR = "c5def5"
CLEAN_UP_LABEL = {CLEAN_UP: ("c2e0c6", "Makes code easier to change, not different")}


class NotOnMainYetError(HelperError):
    """The repo doesn't hold the plan that the person said yes to."""

    def __init__(self, repo: str, names: Iterable[str]) -> None:
        """Say which files, and what to do about it."""
        super().__init__(
            f"The main branch of {repo} doesn't hold {' and '.join(names)} the way "
            "they said yes to it. Check that this is the right repo, and merge "
            f"{PLANNING_FOLDER} there first. Nothing was filed."
        )


class Filed(NamedTuple):
    """What became of one epic or issue."""

    id: str
    number: int
    what: str


class StoppedError(HelperError):
    """GitHub failed halfway. What was filed stays, and the next run finds it."""

    def __init__(self, cause: HelperError, done: list[Filed]) -> None:
        """Say why, and how far it came."""
        self.exit_code = cause.exit_code
        so_far = _list([each for each in done if each.what == NEW]) or "nothing new"
        super().__init__(
            f"{cause}\nFiled so far: {so_far}. Run this again to carry on."
        )


NEW, THERE, CHANGED = "new", "there", "changed"
BY_HAND, LEFT_OVER = "by hand", "left over"
SAID = {
    NEW: "Filed: {}.",
    THERE: "Filed before, and left as it is: {}.",
    CHANGED: "Filed before, and brought up to date: {}.",
    BY_HAND: "Changed by hand on GitHub since, so it was left alone: {}. Ask the "
    "person which words hold.",
    LEFT_OVER: "Still open, and not in the plan anymore: {}. Ask the person whether to "
    "close it.",
}


def check_yes(client: Client, repo: str, app: Path, message: str) -> None:
    """Refuse to file anything but what the person said yes to.

    The merge gate reads the list from the main branch, so it has to be there too.

    Raises:
        ApprovalError: The yes is missing, or it doesn't cover the list as it is.
        NotOnMainYetError: The repo holds another list, or none.
        HelperError: GitHub failed.
    """
    names = covered(app)
    check(app, "epic", message, names)
    on_main = files_on_github(client, repo)
    paths = {name: f"{PLANNING_FOLDER}/{name}" for name in names}
    if wrong := [
        name
        for name, path in paths.items()
        if on_main.get(path) != git_hash((app / path).read_bytes())
    ]:
        raise NotOnMainYetError(repo, wrong)


class Filer:
    """Files one plan in one repo."""

    def __init__(self, client: Client, repo: str, app: Path, scope: Scope) -> None:
        """Look at what's there already."""
        self._where = (client, repo)
        self._plan = (scope, app)
        self._there = _find_marked(client, repo)
        self._numbers = {
            name: int(each["number"]) for name, each in self._there.items()
        }

    def file(self, epics: tuple[Epic, ...]) -> Iterator[Filed]:
        """File what's missing, in order, and yield what became of each one.

        Raises:
            HelperError: GitHub failed. What was yielded before that is done.
        """
        for epic in epics:
            for name, (color, about) in _labels_for(epic).items():
                label = {"name": name, "color": color, "description": about}
                ensure_label(*self._where, label)
            yield self._file_epic(epic)
            has_new = False
            for issue in epic.issues:
                filed = self._file_issue(issue, epic)
                has_new = has_new or filed.what == NEW
                yield filed
            self._link(epic, has_new)

    def left_over(self, epics: tuple[Epic, ...]) -> Iterator[Filed]:
        """Yield each open issue whose ID isn't in the plan anymore."""
        known = {epic.id for epic in epics}
        known |= {issue.id for epic in epics for issue in epic.issues}
        for name, issue in self._there.items():
            if name not in known and issue["state"] == "open":
                yield Filed(name, self._numbers[name], LEFT_OVER)

    def planned(self, epics: tuple[Epic, ...], number: int) -> tuple[str, str] | None:
        """Return the title and the text that the plan has for a filed issue.

        It's None when the issue isn't in the plan, or names one that isn't filed.
        """
        for epic in epics:
            for issue in epic.issues:
                named = {epic.id, *issue.waits_for}
                if self._numbers.get(issue.id) == number and named <= {*self._numbers}:
                    return issue.title, self._write(issue, epic)
        return None

    def _file_epic(self, epic: Epic) -> Filed:
        """File an epic, or leave the one that's there as it is."""
        if epic.id in self._there:
            return Filed(epic.id, self._numbers[epic.id], THERE)
        labels = [EPIC_LABEL, _own_label(epic)]
        if epic.is_refactor:
            labels.append(CLEAN_UP)
        return self._create(epic.id, f"epic: {epic.title}", write_epic(epic), labels)

    def _file_issue(self, issue: Issue, epic: Epic) -> Filed:
        """File an issue, or bring one that nobody has built yet up to date."""
        scope, _ = self._plan
        text = self._write(issue, epic)
        found = self._there.get(issue.id)
        if found is None:
            labels = [READY, _own_label(epic), PRIORITY]
            if issue.is_refactor:
                labels.append(CLEAN_UP)
            elif not (issue.waits_for or scope.spec.is_in_code):
                labels.append(SKELETON)
            return self._create(issue.id, issue.title, text, labels)
        what = _compare(found, text)
        if what == CHANGED:
            body = f"{MARKER.format(issue.id)}\n{text}"
            changes = {"title": issue.title, "body": body}
            edit_issue(*self._where, self._numbers[issue.id], changes)
        return Filed(issue.id, self._numbers[issue.id], what)

    def _write(self, issue: Issue, epic: Epic) -> str:
        """Return what an issue says on GitHub, under its hidden line."""
        # Every issue it names comes before it, so each one has its number by now.
        words = write_issue(issue, epic, *self._plan, self._call)
        return finish_page([words], *FROM).strip()

    def _create(self, name: str, title: str, body: str, labels: list[str]) -> Filed:
        """File one, unless another run was faster, and remember its number."""
        content = {"title": title, "body": body, "labels": labels}
        made = create_issue(*self._where, content, name)
        self._numbers[name] = int(made["number"])
        return Filed(name, self._numbers[name], NEW if made["created"] else THERE)

    def _link(self, epic: Epic, is_new: bool) -> None:
        """Link the issues to their epic, and put them in the plan's order.

        Somebody may have moved them since. That order stays until a new one comes.
        """
        wanted = [self._numbers[issue.id] for issue in epic.issues]
        now = add_children(*self._where, self._numbers[epic.id], wanted).numbers
        order = wanted + [number for number in now if number not in wanted]
        if is_new and now != order:
            order_children(*self._where, self._numbers[epic.id], order)

    def _call(self, name: str) -> str:
        """Name an epic or issue the way GitHub links it."""
        return f"#{self._numbers[name]}"


def report(done: list[Filed]) -> str:
    """Say what became of everything, one line for each kind."""
    lines = (
        words.format(_list(found))
        for what, words in SAID.items()
        if (found := [each for each in done if each.what == what])
    )
    return "\n".join(lines)


def _list(found: list[Filed]) -> str:
    """Name each one by its ID and its number."""
    return ", ".join(f"{each.id} (#{each.number})" for each in found)


def _find_marked(client: Client, repo: str) -> dict[str, Any]:
    """Return the first issue that carries each ID, open or closed.

    A stranger can copy the hidden line, so only an issue by a bot or by somebody
    who works on the repo counts.
    """
    found: dict[str, Any] = {}
    for issue in list_issues(client, repo):
        lines = (issue.get("body") or "").splitlines() if is_trusted(issue) else []
        for marked in filter(None, map(MARKED.fullmatch, lines)):
            found.setdefault(marked[1], issue)
    return found


def _compare(found: Any, text: str) -> str:
    """Say whether an issue on GitHub needs the plan's newest words.

    A new title alone doesn't count, because it can't be told from one that somebody
    changed on GitHub.
    """
    held = without_marker(found["body"])
    if held == text or found["state"] == "closed":
        return THERE
    return CHANGED if is_as_made(held) else BY_HAND


def without_marker(body: str) -> str:
    """Return what an issue says to a reader."""
    lines = body.splitlines()
    return "\n".join(line for line in lines if not MARKED.fullmatch(line)).strip()


def _labels_for(epic: Epic) -> dict[str, tuple[str, str]]:
    """Return the color and the meaning of every label that an epic needs."""
    more = CLEAN_UP_LABEL if epic.is_refactor else {}
    return LABELS | more | {_own_label(epic): (EPIC_COLOR, epic.title)}


def _own_label(epic: Epic) -> str:
    """Return the label that holds an epic and its issues together."""
    return f"{EPIC_LABEL}:{epic.id}"
