"""Tell the merge gate what the person said yes to with "Build it now".

A report isn't on the epic's list. It names its own risky changes, the person reads
those right before the question, and their answer is kept under the report. It counts
only for the message that the caller read in chat, and only for the words they saw.
"""

import hashlib
import re
from collections.abc import Iterable
from typing import Any

from goblin.approvals.risks import DELETING, IN_USE, LAUNCHED, Closing, read_main
from goblin.approvals.source import MESSAGE, ApprovalError, confirm
from goblin.approvals.store import steps_with_a_yes
from goblin.epic.data import KINDS
from goblin.github.client import Client
from goblin.github.issues import is_trusted

NOW, BACKLOG = "now", "backlog"
WAITS = "**Waiting for an answer:** build it now, or add it to the backlog?"
ANSWERED = "**Their answer:** {answer} (chat:{message}, about version {version})"
SAID = re.compile(
    re.escape(ANSWERED)
    .replace(r"\{answer\}", f"(?P<answer>{NOW}|{BACKLOG})")
    .replace(r"\{message\}", f"(?P<message>{MESSAGE.pattern})")
    .replace(r"\{version\}", "(?P<version>[0-9a-f]{12})"),
    re.ASCII,
)
# The hidden line's name, which every issue of one report shares.
OF_A_REPORT = re.compile(
    r"^<!-- goblin:(?P<name>flare-[0-9a-f]{16}(?:-after-[0-9]+)?)(?:\.[0-9])? -->\r?$",
    re.MULTILINE,
)
# What stands in front of a kind of risk, where the plan names an issue.
RISK = "Risk"
RISKY = re.compile(rf"^- \*\*{RISK} \((?P<kinds>[^)\n]+)\):\*\* .+$", re.MULTILINE)

NOT_NOW = 'They haven\'t said "Build it now" about #{}, so nobody agreed to its risks.'
CHANGED = "#{} changed after they said yes to it. Show it and ask again."


def agreed_in_reports(
    client: Client, repo: str, closing: Closing, held: str | None
) -> frozenset[str] | None:
    """Return the kinds of risk that "Build it now" covers, or None without a report.

    Deleting data is left out once real people may use the app, as in the plan.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        closing: The issues that a change closes.
        held: The person's message, which the caller read in chat.

    Raises:
        ApprovalError: There's a report, and no yes to go by.
        GitHubError: GitHub failed.
    """
    reports = [
        issue
        for issue in _find_first(closing.filed)
        if issue["number"] in closing.numbers
    ]
    if not reports:
        return None
    kinds = set().union(*(_agreed_kinds(issue, held) for issue in reports))
    if DELETING in kinds:
        on_main = read_main(client, repo)
        if IN_USE & steps_with_a_yes(on_main) or on_main(LAUNCHED) is not None:
            kinds.discard(DELETING)
    return frozenset(kinds)


def name_of(issue: Any) -> str | None:
    """Return the name of the report an issue belongs to, unless a stranger wrote it."""
    found = _find_line(issue)
    return found["name"] if found else None


def fingerprint(issues: Iterable[Any]) -> str:
    """Name exactly these words, so an answer can't cover others."""
    texts = (f"{each['title']}\n{without_answer(each['body'])}" for each in issues)
    words = "\n".join(texts)
    return hashlib.sha256(words.encode()).hexdigest()[:12]


def without_answer(body: str) -> str:
    """Return what a report says, apart from the question or the answer under it."""
    body = one_ending(body)
    last = last_line(body)
    if last == WAITS or SAID.fullmatch(last):
        body = body.rstrip().removesuffix(last)
    return body.rstrip()


def one_ending(body: str) -> str:
    """End each line the same way. GitHub's website saves a text with another one."""
    return body.replace("\r\n", "\n")


def last_line(body: str | None) -> str:
    """Return the only line where an answer counts. A quote can't get there."""
    return (body or "").rstrip().rpartition("\n")[2]


def _find_line(issue: Any) -> re.Match[str] | None:
    """Return the hidden line of a report."""
    return OF_A_REPORT.search(issue["body"] or "") if is_trusted(issue) else None


def _find_first(filed: list[Any]) -> list[Any]:
    """Return the first issue with each report's hidden line, as when it was filed.

    So a copy of a report, with the answer under it, lends its yes to nothing.
    """
    first: dict[str, Any] = {}
    for issue in filed:
        if found := _find_line(issue):
            first.setdefault(found[0].rstrip(), issue)
    return [*first.values()]


def _agreed_kinds(issue: Any, held: str | None) -> set[str]:
    """Return the kinds of risk in one report, if they said yes to exactly this."""
    said = SAID.fullmatch(last_line(issue["body"]))
    if not said or said["answer"] != NOW:
        raise ApprovalError(NOT_NOW.format(issue["number"]))
    confirm(said["message"], held)
    if said["version"] != fingerprint([issue]):
        raise ApprovalError(CHANGED.format(issue["number"]))
    named = ", ".join(risk["kinds"] for risk in RISKY.finditer(issue["body"]))
    return {*named.split(", ")} & {*KINDS}
