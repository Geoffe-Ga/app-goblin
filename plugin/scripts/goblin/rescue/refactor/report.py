"""Say what a clean-up changed, in a few numbers and one paragraph.

Both sides are read out of git in the same way: the app as it was when its clean-up
was planned, and as it is now. A number that got worse is named like any other.
"""

import json
import tempfile
import zipfile
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from goblin.epic.data import Epic, count, epic_path, read_epics
from goblin.rescue.files import Place, read_app
from goblin.rescue.refactor.measure import EASY, OUTSIDE, measure
from goblin.rescue.repair.behavior import read_record
from goblin.safety.secrets import git
from goblin.spec.data import SpecError
from goblin.state.look import PLANNING_FOLDER

NO_EPIC = "There's no clean-up in {} to report on."
NO_SUCH = "{} isn't a clean-up in this app's plan. These are: {}."
NO_START = (
    "Git can't say when {} was planned. Get the whole history with "
    "`git fetch --unshallow`, and look from the main branch, after the plan is merged."
)

HARD = "Functions that are hard to follow"
MOST_WAYS = "The most ways through one function"
LINES = "Lines of code"
VISITS = "Visits that watch the app"

TITLE = "{}, {}: the app when this was planned, and now ({} to {})"
NUMBER = "- {}: {:,} before, {:,} now.{}"
WORSE = " **That's worse.**"
EASIER = "This code is easier to change than before the clean-up."
SAME = "This code is about as hard to change as before the clean-up."
HARDER = "This code is harder to change than before the clean-up."
FOLLOWS = f"With up to {EASY} ways through it, a function is easy to follow."
WENT = "{} {} hard to follow before, and {} {} now."
MOST = "The most tangled one had {} ways through it, and now the most is {}."
GOT_WORSE = "What got worse: {}."
NOTHING_WORSE = "None of these numbers got worse."
MORE_LINES = "the code is {} longer"
FEWER_VISITS = "the app is watched by {} less"
HARDER_ONE = "{} in {} has {} ways through it, up from {}"
NEW_ONE = "{} in {} is new and has {} ways through it"
SCOPE = (
    "Everything that was merged in between counts here, the clean-up and all else. The "
    "numbers don't say whether the app still does the same. The visits do."
)
UNREAD = "Not counted:"


@dataclass(frozen=True)
class Numbers:
    """What could be counted in the app, at one commit."""

    ways: Mapping[tuple[str, str], int]
    hard: int
    over: int
    lines: int
    visits: int
    unread: list[str] = field(default_factory=list)

    @property
    def most(self) -> int:
        """Return the most ways through one function."""
        return max(self.ways.values(), default=0)


@dataclass(frozen=True)
class Report:
    """An epic, and the app before and after it."""

    epic: Epic
    start: str
    end: str
    before: Numbers
    now: Numbers


def compare(app: Path, name: str | None = None) -> Report:
    """Count the app as it was when a clean-up was planned, and as it is now.

    Args:
        app: A clone of the app's repo, with its main branch up to date.
        name: The ID of the clean-up in the app's plan. Without one, the newest.

    Raises:
        SpecError: There's no such clean-up.
        GitError: Git can't read the repo.
        BehaviorError: The visits are damaged.
        OSError: A file can't be read or written.
    """
    epic = _find_epic(app, name)
    start = _find_start(app, epic)
    end = git(app, "rev-parse", "HEAD").strip()
    return Report(epic, start, end, _count_at(app, start), _count_at(app, end))


def _find_epic(app: Path, name: str | None) -> Epic:
    """Return the clean-up with this ID, or the newest one."""
    epics = read_epics(app) if epic_path(app).is_file() else ()
    ours = {epic.id: epic for epic in epics if epic.is_refactor}
    if not ours:
        raise SpecError(NO_EPIC.format(PLANNING_FOLDER))
    if name and name not in ours:
        raise SpecError(NO_SUCH.format(name, ", ".join(ours)))
    return ours[name or [*ours][-1]]


def _find_start(app: Path, epic: Epic) -> str:
    """Return the commit that brought the plan. It holds the plan and no clean-up."""
    file = f"./{epic_path(app).relative_to(app).as_posix()}"
    first = epic.issues[0]
    # Only what reached this branch counts, and not each step on the way there.
    found = git(
        app, "log", "--first-parent", "--reverse", "--format=%H", "--", file
    ).split()
    for commit in found:
        if _holds(git(app, "show", f"{commit}:{file}"), first.id, first.title):
            return commit
    raise SpecError(NO_START.format(epic.id))


def _holds(text: str, name: str, title: str) -> bool:
    """Say whether a version of the plan has this issue in it."""
    try:
        epics = json.loads(text)["epics"]
        issues = [
            (each["id"], each["title"]) for epic in epics for each in epic["issues"]
        ]
    except (ValueError, KeyError, TypeError):
        return False
    return (name, title) in issues


def _count_at(app: Path, commit: str) -> Numbers:
    """Count the app at one commit, in a copy that's gone afterwards."""
    with tempfile.TemporaryDirectory() as held:
        packed, folder = Path(held, "app.zip"), Path(held, "app")
        git(app, "archive", "--format=zip", f"--output={packed}", commit)
        folder.mkdir()
        with zipfile.ZipFile(packed) as files:
            files.extractall(folder)
        return _count(folder)


def _count(folder: Path) -> Numbers:
    """Count what's in a folder."""
    texts = read_app(folder).texts
    found = measure(texts)
    ways: dict[tuple[str, str], int] = {}
    everything = [(path, each) for path, held in found.files.items() for each in held]
    for path, each in everything:
        ways[path, each.name] = max(each.ways, ways.get((path, each.name), 0))
    over = [each.over for _, each in everything if each.over]
    lines = "\n".join(texts[path] for path in found.files).splitlines()
    return Numbers(
        ways,
        len(over),
        sum(over),
        len([*filter(str.strip, lines)]),
        len(read_record(folder).get("visits", [])),
        found.unread,
    )


def describe(report: Report) -> str:
    """Return the numbers, one paragraph about them, and what they leave out."""
    before, now = report.before, report.now
    title = TITLE.format(
        report.epic.id, report.epic.title, report.start[:7], report.end[:7]
    )
    rows = (
        (HARD, before.hard, now.hard, now.hard > before.hard),
        (MOST_WAYS, before.most, now.most, now.most > max(before.most, EASY)),
        (LINES, before.lines, now.lines, now.lines > before.lines),
        (VISITS, before.visits, now.visits, now.visits < before.visits),
    )
    numbers = "\n".join(
        NUMBER.format(name, was, is_now, WORSE if worse else "")
        for name, was, is_now, worse in rows
    )
    parts = [title, numbers, _write_paragraph(before, now), SCOPE]
    if now.unread:
        parts.append("\n".join([UNREAD, *(f"- {each}." for each in now.unread)]))
    return "\n\n".join(parts)


def _write_paragraph(before: Numbers, now: Numbers) -> str:
    """Say in plain words whether it helped, and what it cost."""
    first = SAME
    if now.over != before.over:
        first = EASIER if now.over < before.over else HARDER
    went = WENT.format(
        count(before.hard, "function"),
        "was" if before.hard == 1 else "were",
        now.hard,
        "is" if now.hard == 1 else "are",
    )
    sentences = [first, went]
    if max(before.most, now.most) > EASY:
        sentences.append(MOST.format(before.most, now.most))
    worse = _join(_find_worse(before, now))
    sentences += [FOLLOWS, GOT_WORSE.format(worse) if worse else NOTHING_WORSE]
    return " ".join(sentences)


def _find_worse(before: Numbers, now: Numbers) -> Iterator[str]:
    """Name everything that's worse than it was."""
    if now.lines > before.lines:
        yield MORE_LINES.format(count(now.lines - before.lines, "line"))
    if now.visits < before.visits:
        yield FEWER_VISITS.format(count(before.visits - now.visits, "visit"))
    anywhere: dict[str, int] = {}
    for (_, name), ways in before.ways.items():
        anywhere[name] = max(ways, anywhere.get(name, 0))
    for (path, name), ways in now.ways.items():
        # A function that moved to another file is still the same one.
        known = None if name == OUTSIDE else anywhere.get(name)
        was = before.ways.get((path, name), known)
        if ways > max(EASY, was or 0):
            text = NEW_ONE if was is None else HARDER_ONE
            yield text.format(name, Place(path), ways, was)


def _join(parts: Iterable[str]) -> str:
    """Write a list the way a person would."""
    *most, last = ["", *parts]
    first = ", ".join(filter(None, most))
    return f"{first}, and {last}" if first else last
