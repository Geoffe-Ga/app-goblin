"""Ask one question about a report, and keep it out of the backlog until it's answered.

"Build it now" is also the yes to every risky change that the report names. So the
person reads those first, and the answer goes with a fingerprint of the words they read.
"""

import hashlib
import re
from typing import Any, NamedTuple

from goblin.approvals.source import MESSAGE, Yes
from goblin.epic.ready import BLOCKED
from goblin.flare.draft import FlareError
from goblin.flare.page import RISK
from goblin.github.client import Client
from goblin.github.issues import (
    describe,
    edit_issue,
    is_trusted,
    list_issues,
    read_issue,
)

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
# The name that every issue of one report shares.
OF_A_REPORT = re.compile(
    r"^<!-- goblin:(?P<name>flare-[0-9a-f]{16}(?:-after-[0-9]+)?)(?:\.[0-9])? -->\r?$",
    re.MULTILINE,
)
RISKY = re.compile(rf"^- \*\*{RISK} \(.*$", re.MULTILINE)

QUESTION = "Build it now, or add it to the backlog?"
ON_THE_LIST = "It's on the list already. Build it now, or leave it there?"
READ_FIRST = "Building it changes these things, so read them first:"
COVERS = '"Build it now" is your yes to {} too.'
START = (
    "Build #{} next, with the drain-lane skill, from its part on switching to the "
    "issue's branch. While another pull request is open, that one gets finished first."
)
LATER = "It gets built when its turn comes."
NOT_A_REPORT = "#{} isn't an open report that flare filed."
CHANGED = (
    "It changed after it was shown, so the answer is about other words. Ask again."
)
PUT_ASIDE = (
    "#{} was put aside while somebody built it. Read there what they tried, tell the "
    'person, and take it up again with "lane.py unpark".'
)


class Asked(NamedTuple):
    """The issues of one report, as the person sees them."""

    issues: list[Any]

    @property
    def version(self) -> str:
        """Name exactly these words, so an answer can't cover others."""
        bodies = [without_answer(each["body"]) for each in self.issues]
        words = "\n".join([*(each["title"] for each in self.issues), *bodies])
        return hashlib.sha256(words.encode()).hexdigest()[:12]

    @property
    def waits(self) -> bool:
        """Say whether nobody has answered yet."""
        return any(_last_line(each["body"]) == WAITS for each in self.issues)

    def as_dict(self) -> dict[str, Any]:
        """Return what to say to the person, and what to keep until they answer."""
        risks = [line for each in self.issues for line in RISKY.findall(each["body"])]
        say = [QUESTION if self.waits else ON_THE_LIST]
        if risks:
            these = "this change" if len(risks) == 1 else "these changes"
            say = [READ_FIRST, "\n".join(risks), f"{say[0]} {COVERS.format(these)}"]
        return {
            "issues": [each["number"] for each in self.issues],
            "say": "\n\n".join(say),
            "version": self.version,
        }


def read_asked(client: Client, repo: str, number: int) -> Asked:
    """Return the report that an issue belongs to.

    Raises:
        FlareError: No open report has this number.
        HelperError: GitHub failed.
    """
    if asked := find_asked(list_issues(client, repo), number):
        return asked
    raise FlareError(NOT_A_REPORT.format(number))


def find_asked(issues: list[Any], number: int) -> Asked | None:
    """Return every open part of the report that an issue belongs to, if it's one."""
    names = {each["number"]: _name_of(each) for each in issues if _is_open(each)}
    if not (name := names.get(number)):
        return None
    found = (each for each in issues if names.get(each["number"]) == name)
    return Asked([each | {"body": one_ending(each["body"])} for each in found])


def answer(
    client: Client, repo: str, asked: Asked, choice: tuple[str, str], yes: Yes
) -> dict[str, Any]:
    """Keep the person's answer in the report, and let it be built.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        asked: The report as it is now.
        choice: "now" or "backlog", and the version that the person saw.
        yes: Their message.

    Raises:
        FlareError: They saw other words, or the work was put aside.
        HelperError: GitHub failed.
    """
    said, version = choice
    if version != asked.version:
        raise FlareError(CHANGED)
    if put_aside := [each["number"] for each in asked.issues if _is_put_aside(each)]:
        raise FlareError(PUT_ASIDE.format(put_aside[0]))
    line = ANSWERED.format(answer=said, message=yes.message, version=version)
    for issue in asked.issues:
        body = f"{without_answer(issue['body'])}\n\n{line}"
        # Somebody can add a label while this runs, so ask which ones there are now.
        now = describe(read_issue(client, repo, issue["number"]))["labels"]
        labels = [name for name in now if name.lower() != BLOCKED]
        edit_issue(client, repo, issue["number"], {"body": body, "labels": labels})
    numbers = [int(each["number"]) for each in asked.issues]
    if said == BACKLOG:
        return {"issues": numbers, "build": None, "do": LATER}
    return {"issues": numbers, "build": numbers[0], "do": START.format(numbers[0])}


def without_answer(body: str) -> str:
    """Return what a report says, apart from the question or the answer under it."""
    body = one_ending(body)
    last = _last_line(body)
    if last == WAITS or SAID.fullmatch(last):
        body = body.rstrip().removesuffix(last)
    return body.rstrip()


def one_ending(body: str) -> str:
    """End each line the same way. GitHub's website saves a text with another one."""
    return body.replace("\r\n", "\n")


def _last_line(body: str | None) -> str:
    """Return the only line where an answer counts. A quote can't get there."""
    return (body or "").rstrip().rpartition("\n")[2]


def _name_of(issue: Any) -> str | None:
    """Return the name of the report an issue belongs to, unless a stranger wrote it."""
    found = OF_A_REPORT.search(issue["body"] or "") if is_trusted(issue) else None
    return found["name"] if found else None


def _is_open(issue: Any) -> bool:
    """Say whether there's anything left to build."""
    return bool(issue["state"] == "open")


def _is_put_aside(issue: Any) -> bool:
    """Say whether the lane gave up on it, after it was answered."""
    if _last_line(issue["body"]) == WAITS:
        return False
    return any(name.lower() == BLOCKED for name in describe(issue)["labels"])
