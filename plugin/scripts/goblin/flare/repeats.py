"""Find the first issue about something, whoever or whatever filed it."""

import hashlib
import re
from collections.abc import Iterable
from typing import Any

from goblin.epic.filer import MARKED as IN_THE_PLAN
from goblin.flare.check import BUG
from goblin.flare.draft import Report
from goblin.github.issues import is_trusted
from goblin.scans.filing import MARKED as BY_A_SCAN
from goblin.scans.finding import quiet

# A scan's own issue, the work that a yes made of it, and one from an earlier report.
SAME_FLAW = re.compile(
    r"^<!-- goblin(?:-finding:|:finding-|:flare-)(?P<name>[0-9a-f]{16})"
    r"(?:-after-[0-9]+)?(?:\.[0-9])? -->\r?$",
    re.MULTILINE,
)
WORD = re.compile(r"[^\W_]{3,}")
# These are in nearly every issue, so sharing them means nothing. They lost their s.
COMMON = frozenset(
    WORD.findall(
        "add and any app are but can doe for from get has have how its make new not "
        "nothing one page see should that the their them then there they thi use want "
        "was when which will with work you your"
    )
)
FEWEST_SHARED = 2
MOST_SHOWN = 10


def name_report(report: Report) -> str:
    """Name a bug by the line where it goes wrong, and a feature by its title.

    A scan names a bug the same way, so either one finds the other's issue.
    """
    if report.kind == BUG:
        return report.whole.code[0].as_finding.fingerprint
    words = " ".join(report.whole.title.lower().split())
    return hashlib.sha256(f"{report.kind}\n{words}".encode()).hexdigest()[:16]


def find_same(issues: Iterable[Any], name: str) -> list[Any]:
    """Return the issues that carry this name, the first one first.

    A stranger can copy a hidden line, so theirs don't count.
    """
    return [
        issue
        for issue in issues
        if is_trusted(issue)
        and any(name == each for each in SAME_FLAW.findall(issue["body"] or ""))
    ]


def describe_first(issue: Any) -> dict[str, Any]:
    """Say what an issue is, and quote its title, which can be anybody's words."""
    return {
        "number": issue["number"],
        "title": quiet(issue["title"]),
        "state": issue["state"],
        "from": _say_origin(issue),
        "url": issue["html_url"],
    }


def find_near(
    issues: Iterable[Any], about: str, files: Iterable[str]
) -> list[dict[str, Any]]:
    """Return the issues that could be about the same thing, the closest first.

    Args:
        issues: Every issue in the repo, open and closed.
        about: What the person said, and other words for it.
        files: The files that the code is in.
    """
    wanted = _split(about)
    named = [*files]
    found = []
    for issue in issues:
        text = f"{issue['title']}\n{issue['body'] or ''}"
        places = [name for name in named if name in text]
        shared = sorted(wanted & _split(text))
        if places or len(shared) >= FEWEST_SHARED:
            shown = describe_first(issue) | {"files": places, "words": shared}
            found.append(shown)
    found.sort(key=lambda each: (-len(each["files"]), -len(each["words"])))
    return found[:MOST_SHOWN]


def _say_origin(issue: Any) -> str:
    """Say who filed an issue, because that decides what can be done with it."""
    lines = (issue["body"] or "").splitlines()
    if not is_trusted(issue):
        return "someone outside"
    if BY_A_SCAN.search(issue["body"] or ""):
        return "a scan"
    return "the plan" if any(map(IN_THE_PLAN.fullmatch, lines)) else "someone here"


def _split(text: str) -> set[str]:
    """Return the words that say something, without the s of a plural."""
    words = (word.removesuffix("s") for word in WORD.findall(text.lower()))
    return {word for word in words if word not in COMMON}
