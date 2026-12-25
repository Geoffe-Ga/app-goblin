"""Put an app's files in the order in which cleaning them up helps the most.

A tangled file that nobody touches can wait. One that changes every week and that
half the app stands on can't, so all three numbers count.
"""

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path

from goblin.rescue.files import App, Place
from goblin.rescue.refactor.measure import EASY, Function, measure
from goblin.rescue.refactor.uses import count_dependents
from goblin.safety.secrets import GitError, git

TANGLE, CHANGES, DEPENDENTS = 50, 25, 25

NO_CODE = "There's no code here that can be counted."
NOTHING = (
    f"Nothing in the {{}} is over {EASY}, so there's nothing to untangle. That's good "
    "news, and it says nothing about whether the app is safe."
)
INTRO = f"""\
These are the files to clean up, the one that helps most first. Each gets up to \
{TANGLE + CHANGES + DEPENDENTS} points: {TANGLE} for how tangled it is, {CHANGES} for \
how often it changed and {DEPENDENTS} for how much of the app depends on it. Full \
points go to the highest number in this app."""
WAYS = f"{{}}, line {{}}: {{}} ways through it. Up to {EASY} is easy to follow."
ESTIMATE = "Outside Python, the ways through a function are a close estimate."
NO_HISTORY = "How often each file changed. There's no history here that git can read"


@dataclass(frozen=True)
class Tangle:
    """One tangled file, and the numbers that put it in its place."""

    path: str
    # Only the ones that are hard to follow, the worst first.
    functions: tuple[Function, ...]
    commits: int | None
    dependents: int | None
    points: int = 0

    @property
    def over(self) -> int:
        """Return how far its functions are over the limit, together."""
        return sum(function.over for function in self.functions)


@dataclass
class Ranking:
    """The tangled files in order, and what the numbers don't cover."""

    tangles: list[Tangle] = field(default_factory=list)
    counted: int = 0
    unread: list[str] = field(default_factory=list)


def rank(folder: Path, app: App) -> Ranking:
    """Rank the files that have at least one function that's hard to follow.

    Args:
        folder: The app's folder, whose git history says what changes often.
        app: What was read of it.
    """
    found = measure(app.texts)
    commits = count_commits(folder)
    dependents = count_dependents(app.texts)
    ranking = Ranking(counted=len(found.files), unread=found.unread)
    if commits is None:
        ranking.unread.append(NO_HISTORY)
    files = [
        Tangle(
            path,
            tuple(sorted(filter(_is_hard, functions), key=_worst_first)),
            None if commits is None else commits[path],
            dependents.get(path),
        )
        for path, functions in found.files.items()
    ]
    highest = (
        _highest(each.over for each in files),
        _highest(each.commits for each in files),
        _highest(each.dependents for each in files),
    )
    scored = (replace(each, points=_score(each, highest)) for each in files)
    ranking.tangles = [each for each in scored if each.over]
    ranking.tangles.sort(key=lambda each: (-each.points, -each.over, each.path))
    return ranking


def _is_hard(function: Function) -> bool:
    """Say whether a function is hard to follow."""
    return function.over > 0


def _worst_first(function: Function) -> tuple[int, int]:
    """Put functions in order."""
    return -function.ways, function.line


def _score(file: Tangle, highest: tuple[int, int, int]) -> int:
    """Return a file's points, measured against the highest numbers in the app."""
    numbers = (file.over, file.commits, file.dependents)
    weights = (TANGLE, CHANGES, DEPENDENTS)
    return round(
        sum(
            weight * number / most
            for weight, number, most in zip(weights, numbers, highest, strict=True)
            if number
        )
    )


def count_commits(folder: Path) -> Counter[str] | None:
    """Return how many commits changed each file, or None without a history."""
    if not (folder / ".git").exists():
        # Git would answer for a repo further up, which isn't the app's.
        return None
    try:
        names = git(folder, "log", "--format=", "--name-only", "--no-renames", "-z")
    except GitError:
        return None
    return Counter(name.strip("\n") for name in names.split("\0") if name.strip("\n"))


def describe(ranking: Ranking) -> str:
    """Return the ranking for a person to read."""
    parts = []
    if not ranking.counted:
        parts.append(NO_CODE)
    elif not ranking.tangles:
        parts.append(NOTHING.format(_count(ranking.counted, "file")))
    else:
        parts.append(INTRO)
        lines = (
            line
            for number, tangle in enumerate(ranking.tangles, 1)
            for line in _describe_file(number, tangle)
        )
        parts.append("\n".join(lines))
        if others := ranking.counted - len(ranking.tangles):
            parts.append(f"In {_count(others, 'more file')}, nothing is over {EASY}.")
        parts.append(ESTIMATE)
    if ranking.unread:
        parts.append("\n".join(["Not counted:", *(f"- {x}." for x in ranking.unread)]))
    return "\n\n".join(parts)


def _describe_file(number: int, tangle: Tangle) -> Iterator[str]:
    """Say where one file stands, and why."""
    yield f"{number}. {Place(tangle.path)}: {_count(tangle.points, 'point')}"
    for each in tangle.functions:
        yield f"   - {WAYS.format(each.name, each.line, each.ways)}"
    facts = [_say_uses(tangle.dependents)]
    if tangle.commits is not None:
        facts.insert(0, f"It changed in {_count(tangle.commits, 'commit')}.")
    yield f"   - {' '.join(facts)}"


def _say_uses(dependents: int | None) -> str:
    """Say what else breaks when a file does."""
    if dependents is None:
        return "What depends on it wasn't looked up."
    if not dependents:
        return "No other file depends on it."
    return f"{_count(dependents, 'other file')} can break when it does."


def _highest(numbers: Iterable[int | None]) -> int:
    """Return the highest number that's known."""
    return max((number for number in numbers if number is not None), default=0)


def _count(number: int, thing: str) -> str:
    """Write a number of things the way a person would."""
    return f"{number} {thing}{'' if number == 1 else 's'}"
