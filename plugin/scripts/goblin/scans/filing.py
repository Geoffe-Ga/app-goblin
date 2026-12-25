"""File a finding as an issue, once.

The hidden line on a finding isn't the one on the goblin's own issues. That one
says that the person agreed to the work, and nobody has agreed to a finding yet.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote as escape

from goblin.github.client import Client
from goblin.github.issues import create_issue, ensure_label, is_trusted, list_issues
from goblin.safety.quote import show_hidden
from goblin.scans.finding import Finding, find_line, quoted, short_title

MOST_FOR_EACH_RUN = 1
MARKER = "<!-- goblin-finding:{} -->"
MARKED = re.compile(r"^<!-- goblin-finding:([0-9a-f]{16}) -->\r?$", re.MULTILINE)
LABEL = {
    "name": "scan",
    "color": "fbca04",
    "description": "Found by a scheduled scan. It waits for a yes.",
}
BODY = """\
{marker}
In [`{file}`, line {line}]({address}):

    {code}

**What goes wrong**

{problem}

**A way to fix it**

{fix}

---

Claude found this in [a scheduled scan]({run}). A script checked that the line is \
in the code, and nobody has checked the rest. Nothing gets built until you say yes. \
Close it as not planned if it's wrong, and no scan files it again.
"""


@dataclass(frozen=True)
class Run:
    """The scan that's going on, and the code it looked at."""

    repo: str
    folder: Path
    commit: str
    server: str
    number: str


@dataclass(frozen=True)
class Result:
    """What became of each finding."""

    filed: tuple[int, ...]
    known: int
    not_there: int
    held_back: int

    @property
    def text(self) -> str:
        """Say it in one line. In a public repo anyone can read a run's log."""
        filed = ", ".join(f"#{number}" for number in self.filed)
        parts = [f"Filed {filed}." if filed else "Nothing new to file."]
        for count, why in (
            (self.known, "filed before"),
            (self.not_there, "dropped, because the code doesn't show it"),
            (self.held_back, "held back for a later run"),
        ):
            if count:
                parts.append(f"{count} {why}.")
        return " ".join(parts)


def filed_before(client: Client, repo: str) -> list[Any]:
    """Return the issues that scans filed, open and closed.

    A stranger's issue doesn't count, or a copied marker could hide a flaw.
    """
    return [
        issue
        for issue in list_issues(client, repo)
        if is_trusted(issue) and MARKED.search(issue.get("body") or "")
    ]


def file_new(client: Client, run: Run, findings: Iterable[Finding]) -> Result:
    """File what's new and really there, up to the most for one run."""
    seen = {
        fingerprint
        for issue in filed_before(client, run.repo)
        for fingerprint in MARKED.findall(issue["body"])
    }
    new: list[tuple[Finding, int]] = []
    known = not_there = 0
    for finding in findings:
        line = find_line(run.folder, finding)
        if line is None:
            not_there += 1
        elif finding.fingerprint in seen:
            known += 1
        else:
            seen.add(finding.fingerprint)
            new.append((finding, line))
    chosen = new[:MOST_FOR_EACH_RUN]
    if chosen:
        ensure_label(client, run.repo, LABEL)
    filed = [
        create_issue(client, run.repo, describe(run, finding, line))["number"]
        for finding, line in chosen
    ]
    return Result(tuple(filed), known, not_there, len(new) - len(chosen))


def describe(run: Run, finding: Finding, line: int) -> dict[str, Any]:
    """Write the issue for one finding."""
    home = f"{run.server}/{run.repo}"
    body = BODY.format(
        marker=MARKER.format(finding.fingerprint),
        file=show_hidden(finding.file),
        line=line,
        address=f"{home}/blob/{run.commit}/{escape(finding.file)}#L{line}",
        code=show_hidden(" ".join(finding.code.split())),
        problem=quoted(finding.problem),
        fix=quoted(finding.fix),
        run=f"{home}/actions/runs/{run.number}",
    )
    return {
        "title": short_title(finding.title),
        "body": body,
        "labels": [LABEL["name"]],
    }
