"""List each risky change before the epic's yes, and hold what isn't on the list.

The person reads RISKS.md, and the merge gate reads the same file. So the yes
covers the changes they saw, and never a whole kind of change.
"""

import re
from collections.abc import Collection, Iterable
from typing import NamedTuple

from goblin.approvals.source import ApprovalError

RISKS_FILE = "RISKS.md"
DELETING = "deleting data"
KINDS = (
    "sign-in",
    "permissions",
    "payments",
    "personal data",
    DELETING,
    "database changes",
    "secrets",
    "new packages",
)
NOTHING = "Nothing in this epic is risky."
EXAMPLE = (
    "- **Issue E2.6 (deleting data):** Deletes old bookings. At worst: a visit "
    "somebody planned is lost. Undo: they can't be recovered after 30 days."
)
# An issue goes by the goblin's own marker, because the list comes before the
# issues are filed. One that's on GitHub already can go by its number, like #12.
LINE = re.compile(
    r"- \*\*Issue (?P<issue>#[1-9][0-9]*|[A-Za-z0-9.-]+) \((?P<kinds>[^)]+)\):\*\* "
    r"(?P<change>\S.*?) At worst: (?P<worst>\S.*?) Undo: (?P<undo>\S.*)"
)
LISTED = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]")


class ListedRisk(NamedTuple):
    """One change the person was told about, and the kinds of risk in it."""

    issue: str
    kinds: frozenset[str]


def read_risks(held: bytes) -> list[ListedRisk]:
    """Return every risky change on the list.

    Raises:
        ApprovalError: A line leaves something out, or the list is missing.
    """
    lines = held.decode(errors="replace").splitlines()
    risks = [_read_line(line) for line in lines if LISTED.match(line)]
    if not risks and NOTHING not in lines:
        raise ApprovalError(
            f'{RISKS_FILE} lists nothing. Write a line like "{EXAMPLE}" for each '
            f'risky change, or "{NOTHING}"'
        )
    return risks


def _read_line(line: str) -> ListedRisk:
    """Read one change, which has to say all of it."""
    found = LINE.fullmatch(line.rstrip())
    if not found:
        raise ApprovalError(
            f"{RISKS_FILE} has a line that doesn't say what changes, the worst that "
            f'could happen and whether it can be undone. Write it like "{EXAMPLE}"'
        )
    kinds = frozenset(found["kinds"].split(", "))
    if not kinds <= {*KINDS}:
        raise ApprovalError(
            f"{RISKS_FILE} names a kind of risk that isn't one of these: "
            f"{', '.join(KINDS)}."
        )
    return ListedRisk(found["issue"], kinds)


def agreed_kinds(
    risks: Iterable[ListedRisk], issues: Collection[str], real_people: bool
) -> frozenset[str]:
    """Return the kinds of risk that the yes covers in these issues.

    Args:
        risks: The list the person said yes to.
        issues: Each name of the issues a change belongs to.
        real_people: Whether the app holds real people's data. Deleting any of it
            waits for the person each time, even when it was on the list.
    """
    kinds = {kind for risk in risks if risk.issue in issues for kind in risk.kinds}
    return frozenset(kinds - {DELETING} if real_people else kinds)
