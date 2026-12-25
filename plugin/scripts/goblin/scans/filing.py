"""File what a scan found as issues, each of them once and only a few at a time.

The hidden line on a finding isn't the one on the goblin's own issues. That one
says that the person agreed to the work, and nobody has agreed to a finding yet.
"""

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote as escape

from goblin.github.client import Client
from goblin.github.issues import create_issue, ensure_label, is_trusted, list_issues
from goblin.safety.quote import show_hidden
from goblin.safety.secrets import hide
from goblin.scans.finding import SEVERITIES, Finding, find_line, quoted, short_title

MOST_FOR_EACH_SCAN = 3
MARKER = "<!-- goblin-finding:{} -->"
MARKED = re.compile(r"^<!-- goblin-finding:([0-9a-f]{16}) -->\r?$", re.MULTILINE)
LABEL = {
    "name": "scan",
    "color": "fbca04",
    "description": "Found by a scheduled scan. It waits for a yes.",
}
BODY = """\
In [`{file}`, line {line}]({address}):

    {code}

**What goes wrong**

{problem}

**A way to fix it**

{fix}

---

Claude found this in [a scheduled scan]({run}) and calls it {severity}. A script \
checked that the line is in the code, and nobody has checked the rest."""
MISUSE = ", and says that someone could misuse it"
WAITS = """\
Nothing gets built until you say yes. Close it as not planned if it's wrong, and no \
scan files it again."""


@dataclass(frozen=True)
class Run:
    """The scan that's going on, and the code it looked at."""

    repo: str
    folder: Path
    commit: str
    server: str
    number: str

    @property
    def home(self) -> str:
        """Return the address of the app's repo."""
        return f"{self.server}/{self.repo}"


@dataclass(frozen=True)
class Draft:
    """An issue that's ready to file, if nobody filed it before."""

    fingerprint: str
    severity: str
    title: str
    body: str
    file: str
    line: int


@dataclass(frozen=True)
class Choice:
    """The drafts to file now, and how many aren't among them."""

    drafts: list[Draft]
    known: int
    held_back: int


@dataclass(frozen=True)
class Result:
    """What became of the drafts."""

    filed: tuple[int, ...]
    known: int
    held_back: int

    @property
    def text(self) -> str:
        """Say it in one line. In a public repo anyone can read a run's log."""
        filed = ", ".join(f"#{number}" for number in self.filed)
        parts = [f"Filed {filed}." if filed else "Nothing new to file."]
        if self.known:
            parts.append(f"{self.known} filed before.")
        if self.held_back:
            parts.append(f"{self.held_back} held back for a later run.")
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


def choose(drafts: Iterable[Draft], seen: Collection[str]) -> Choice:
    """Pick the worst of what's new, up to the most for one scan.

    Args:
        drafts: What was found.
        seen: The fingerprints of what was filed before.
    """
    given = list(drafts)
    new = {draft.fingerprint: draft for draft in given if draft.fingerprint not in seen}
    ranked = sorted(new.values(), key=lambda draft: SEVERITIES.index(draft.severity))
    chosen = ranked[:MOST_FOR_EACH_SCAN]
    return Choice(chosen, len(given) - len(new), len(new) - len(chosen))


def file_worst(client: Client, repo: str, drafts: Iterable[Draft]) -> Result:
    """File the worst of what's new as issues."""
    seen = {
        fingerprint
        for issue in filed_before(client, repo)
        for fingerprint in MARKED.findall(issue["body"])
    }
    choice = choose(drafts, seen)
    if choice.drafts:
        ensure_label(client, repo, LABEL)
    filed = tuple(_file(client, repo, draft) for draft in choice.drafts)
    return Result(filed, choice.known, choice.held_back)


def _file(client: Client, repo: str, draft: Draft) -> int:
    """File one issue and return its number."""
    content = {
        "title": draft.title,
        "body": f"{MARKER.format(draft.fingerprint)}\n{draft.body} {WAITS}\n",
        "labels": [LABEL["name"]],
    }
    return int(create_issue(client, repo, content)["number"])


def draft_findings(run: Run, findings: Iterable[Finding]) -> list[Draft]:
    """Write an issue for each finding that the code itself shows."""
    placed = ((finding, find_line(run.folder, finding)) for finding in findings)
    return [_draft(run, finding, line) for finding, line in placed if line]


def _draft(run: Run, finding: Finding, line: int) -> Draft:
    """Write the issue for one finding."""
    body = BODY.format(
        file=show_hidden(finding.file),
        line=line,
        address=f"{run.home}/blob/{run.commit}/{escape(finding.file)}#L{line}",
        code=show_hidden(" ".join(finding.code.split())),
        problem=quoted(finding.problem),
        fix=quoted(finding.fix),
        run=f"{run.home}/actions/runs/{run.number}",
        severity=finding.severity + (MISUSE if finding.hole else ""),
    )
    # The line can hold a key, and then the other words may repeat it.
    title, body = hide(f"{short_title(finding.title)}\n{body}").split("\n", 1)
    return Draft(
        fingerprint=finding.fingerprint,
        severity=finding.severity,
        title=title,
        body=body,
        file=finding.file,
        line=line,
    )
