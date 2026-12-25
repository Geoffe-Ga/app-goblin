"""Show the whole list before the yes, with the risky changes first.

The person reads EPIC.md. RISKS.md holds the same risky changes, one to a line, for
the merge gate. Both are made from the data, so one can't say more than the other.
"""

from collections.abc import Iterator
from pathlib import Path

from goblin.approvals.store import ask
from goblin.epic.data import Epic, Issue, Risk, count, epic_path
from goblin.epic.page import finish
from goblin.spec.data import SpecError
from goblin.spec.page import plain

LIST_FILE, RISKS_FILE = "EPIC.md", "RISKS.md"
NOTHING = "Nothing in this epic is risky."
INTRO = """\
**This is everything that gets built,** {issues} in the order they come. An issue is \
one small piece of work. After your yes, they get built and merged one at a time. \
You're only asked about something that isn't on this list, or that only you can do.

Your yes covers this list and nothing else. If the list changes, you're asked again."""
RISKS_INTRO = """\
Each of these could hurt the app or the people in it if it went wrong. The words in \
brackets say what kind of risk it is.

**Your yes covers every change of that kind in that issue,** and not only the one \
described. After a yes to a deposit, a second payment in the same issue wouldn't be \
asked about again. A kind that isn't listed for an issue still stops and asks you."""
GATE_INTRO = """\
The yes to the epic covers these kinds of risk, each in its own issue. The merge gate \
holds a risky change of a kind that isn't listed for the issue it closes."""


def make_list(app: Path, epics: tuple[Epic, ...], title: str) -> dict[Path, str]:
    """Return the list for the person and the one for the gate, by their places."""
    risks = list(_write_risks(epics))
    data = epic_path(app)
    return {
        data.with_name(LIST_FILE): finish(
            f"{title}: the epic", _write_list(epics, risks)
        ),
        data.with_name(RISKS_FILE): finish(
            "Risky changes", "\n\n".join([GATE_INTRO, "\n".join(risks) or NOTHING])
        ),
    }


def covered(app: Path) -> tuple[str, ...]:
    """Name the files that the yes to the epic covers.

    The data is one of them. It holds the words of each issue, so a change there
    needs a new yes as much as a change of the list.
    """
    return LIST_FILE, RISKS_FILE, epic_path(app).name


def show(app: Path, pages: dict[Path, str]) -> str:
    """Take the fingerprint of what the person is about to see, and return the list.

    Args:
        app: The app's repo.
        pages: Every page, made from the data as it is now.

    Raises:
        SpecError: A page there now isn't made from this data.
        ApprovalError: The state file is damaged.
        OSError: A file can't be read or written.
    """
    for path, text in pages.items():
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            raise SpecError(
                f"{path} isn't made from {epic_path(app).name} as it is now. "
                'Run "write" first, so they say yes to what gets built.'
            )
    ask(app, "epic", covered(app))
    page = pages[epic_path(app).with_name(LIST_FILE)]
    return page.rpartition("\n\n")[0]


def _write_list(epics: tuple[Epic, ...], risks: list[str]) -> str:
    """Return the risky changes, and then every issue in order."""
    issues = count(sum(len(epic.issues) for epic in epics), "issue")
    parts = [INTRO.format(issues=issues), "## Risky changes, so read these first"]
    parts += [RISKS_INTRO, "\n".join(risks)] if risks else [NOTHING]
    for epic in epics:
        parts += [f"## {epic.id}. {plain(epic.title)}", plain(epic.outcome)]
        parts.append("\n".join(map(_write_line, epic.issues)))
    return "\n\n".join(parts)


def _write_line(issue: Issue) -> str:
    """Say what an issue does in plain words, and whether it's risky."""
    risky = " **Risky, see above.**" if issue.risks else ""
    return f"- **{issue.id}:** {plain(issue.plain)}{risky}"


def _write_risks(epics: tuple[Epic, ...]) -> Iterator[str]:
    """Yield one line for each risky change, in the form that the gate reads."""
    for epic in epics:
        for issue in epic.issues:
            yield from (_write_risk(issue, risk) for risk in issue.risks)


def _write_risk(issue: Issue, risk: Risk) -> str:
    """Say what changes, the worst that could happen, and if it can be undone."""
    return plain(
        f"- **Issue {issue.id} ({', '.join(risk.kinds)}):** {risk.change} "
        f"At worst: {risk.worst} Undo: {risk.undo}"
    )
