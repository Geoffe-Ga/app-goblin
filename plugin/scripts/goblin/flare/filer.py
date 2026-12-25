"""File a report once, and put a second one under the first."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.approvals.report_yes import WAITS, without_answer
from goblin.epic.filer import LABELS as PLAN_LABELS
from goblin.epic.filer import READY
from goblin.epic.ready import BLOCKED
from goblin.flare.answer import Asked, find_asked
from goblin.flare.draft import FlareError, Report
from goblin.flare.page import Around, write_issue, write_note, write_title
from goblin.flare.repeats import describe_first, find_same, name_report
from goblin.github.client import Client
from goblin.github.issues import (
    MARKER,
    add_comment,
    create_issue,
    ensure_label,
    is_trusted,
    list_issues,
    read_issue,
)
from goblin.github.pages import read_all
from goblin.github.repo import look_at_repo
from goblin.lane.park import LABEL as PUT_ASIDE

NAME = "flare-{}"
LABELS = {
    "bug": ("d73a4a", "Something doesn't work"),
    "feature": ("a2eeef", "Something new"),
    "P0": ("b60205", "People lose something, or nobody can use the app"),
    "P1": ("d93f0b", "A main part of the app is broken"),
    "P2": PLAN_LABELS["P2"],
    "P3": ("c2e0c6", "Small, and it can wait"),
    READY: PLAN_LABELS[READY],
    BLOCKED: (PUT_ASIDE["color"], PUT_ASIDE["description"]),
}
IN_PUBLIC = (
    "Nothing was filed. Anyone can read this repo, and someone could misuse this "
    "before it's fixed. Tell the person in chat, and nowhere else. After their yes, "
    'file an issue in their name that says "Fix something private" and no more, and '
    "fix it in one go."
)
# What to do about a first issue that flare didn't file, by who did.
THEN = {
    "a scan": "Show it with findings.py, as the scans skill says. The yes to it turns "
    "it into work.",
    "the plan": "It's in the plan already, so it gets built in its turn. Say so, and "
    "ask nothing.",
    "someone here": "It's on the list already. Ask whether to build it now or leave it "
    "there. For now, switch to its branch with the drain-lane skill.",
}
CLOSED = "#{} is closed. File the report, and it will say that this came up before."
NOT_OURS = (
    "Someone outside wrote #{}, so nobody here agreed to it. File the person's own "
    'report, and name that one in "related".'
)


@dataclass(frozen=True)
class Writer:
    """Writes the issues of one report."""

    report: Report
    app: Path
    # Closed issues about the same thing.
    before: tuple[int, ...]

    @property
    def labels(self) -> list[str]:
        """Return what a picker and a person look for.

        The last one keeps it out of the backlog until the person has answered.
        """
        return [self.report.kind, self.report.priority, READY, BLOCKED]

    def write(self, place: int, waits_for: tuple[int, ...]) -> dict[str, Any]:
        """Return the title, the text and the labels of one issue."""
        report = self.report
        piece, of = report.pieces[place], len(report.pieces)
        around = Around(waits_for, self.before, report.seen.related, place + 1, of)
        body = write_issue(report, piece, around, self.app)
        return {"title": write_title(piece), "body": body, "labels": self.labels}


def file_report(client: Client, repo: str, app: Path, report: Report) -> dict[str, Any]:
    """File a report, or add it to the open issue about the same line of code.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        app: The app's folder, which the draft was checked against.
        report: What to file.

    Returns:
        What was filed, the first issue if there was one, closed ones about it, and
        what to ask the person.

    Raises:
        FlareError: It would tell strangers about a hole.
        HelperError: GitHub failed. Run it again, and it goes on where it stopped.
    """
    _refuse_in_public(client, repo, report)
    name = name_report(report)
    issues = list_issues(client, repo)
    same = find_same(issues, name)
    before = tuple(int(each["number"]) for each in same if each["state"] == "closed")
    first = next((each for each in same if each["state"] == "open"), None)
    writer = Writer(report, app, before)
    # A run that stopped halfway finds its own first issue here.
    if first and _without_marker(first["body"]) != writer.write(0, ())["body"]:
        answer = _put_under(client, repo, first, report)
        answer |= _say_next(first, find_asked(issues, first["number"]))
    else:
        marker = NAME.format(name) + (f"-after-{before[-1]}" if before else "")
        filed = [*_file_pieces(client, repo, writer, marker)]
        asked = Asked([read_issue(client, repo, each["number"]) for each in filed])
        answer = {"filed": filed, "first": None, "note": None, "ask": asked.as_dict()}
    return answer | {"before": [*before]}


def _file_pieces(
    client: Client, repo: str, writer: Writer, marker: str
) -> Iterator[dict[str, Any]]:
    """File each piece that isn't there yet. Each one waits for the one before."""
    for name in writer.labels:
        color, about = LABELS[name]
        label = {"name": name, "color": color, "description": about}
        ensure_label(client, repo, label)
    waits_for: tuple[int, ...] = ()
    for place in range(len(writer.report.pieces)):
        ending = f".{place + 1}" if place else ""
        content = writer.write(place, waits_for)
        content["body"] += f"\n\n{WAITS}"
        filed = create_issue(client, repo, content, marker + ending)
        waits_for = (int(filed["number"]),)
        yield filed


def add_to_first(
    client: Client, repo: str, number: int, report: Report
) -> dict[str, Any]:
    """Add a report to an issue that says the same thing in other words.

    Raises:
        FlareError: The issue is closed or a stranger's, or strangers would read about
            a hole.
        HelperError: GitHub failed.
    """
    _refuse_in_public(client, repo, report)
    issues = list_issues(client, repo)
    first = read_issue(client, repo, number)
    if first["state"] != "open":
        raise FlareError(CLOSED.format(number))
    if not is_trusted(first):
        raise FlareError(NOT_OURS.format(number))
    answer = _put_under(client, repo, first, report)
    return answer | _say_next(first, find_asked(issues, number)) | {"before": []}


def _say_next(first: Any, asked: Asked | None) -> dict[str, Any]:
    """Return the question about a first issue, or what to do when it has none."""
    if asked:
        return {"ask": asked.as_dict()}
    return {"ask": None, "do": THEN[describe_first(first)["from"]]}


def _refuse_in_public(client: Client, repo: str, report: Report) -> None:
    """Keep a hole out of a repo that anyone can read. Only a clear no counts."""
    if report.is_hole and look_at_repo(client, repo)["private"] is not True:
        raise FlareError(IN_PUBLIC)


def _put_under(client: Client, repo: str, first: Any, report: Report) -> dict[str, Any]:
    """Add a note to an issue, once however many times this runs."""
    number, words = int(first["number"]), write_note(report)
    said = read_all(client, f"/repos/{repo}/issues/{number}/comments")
    there = (each["html_url"] for each in said if each["body"] == words)
    note = next(there, None) or add_comment(client, repo, number, words)["url"]
    return {"filed": [], "first": describe_first(first), "note": note}


def _without_marker(body: str | None) -> str:
    """Return what an issue says under its hidden line, without an answer."""
    opening, _, rest = without_answer(body or "").partition("\n")
    return rest if opening.startswith(MARKER.partition("{")[0]) else opening
