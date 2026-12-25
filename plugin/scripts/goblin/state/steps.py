"""Name the step an app is on, from its planning files.

The path is the table in docs/goblin/SPEC.md. Files alone can tell the first
seven steps apart. Later ones depend on issues and pull requests. A half-built
app has a start of its own.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Found:
    """What a look at a folder or a repo turned up."""

    files: frozenset[str] = frozenset()
    interview_done: bool = False
    has_repo: bool = False
    half_built: bool = False


@dataclass(frozen=True)
class Step:
    """One step of the path, the fact that puts an app there, and what to do.

    The skill is the one that does the step. It may not be written yet. The
    rescue has no number, because it comes before the path.
    """

    number: int | None
    step: str
    why: str
    next: str
    skill: str

    def as_dict(self) -> dict[str, int | str | None]:
        """Return the step in a form that turns into JSON."""
        return asdict(self)


def _without(name: str) -> Callable[[Found], bool]:
    """Match an app that doesn't have this planning file yet."""
    return lambda found: name not in found.files


def _before_the_interview(found: Found) -> bool:
    """Match an app with neither answers nor the decisions that follow them."""
    return not found.interview_done and "DECISIONS.md" not in found.files


# The first fact that's true decides.
_PATH: tuple[tuple[Callable[[Found], bool], Step], ...] = (
    (
        lambda found: found.half_built,
        Step(
            None,
            "Rescue",
            "There's code here and no IDEA.md.",
            "Ask whether this is the app they mean. If it is, find out what it was "
            "built with and who can sign in, and back it up before any change.",
            "rescue-audit",
        ),
    ),
    (
        _without("IDEA.md"),
        Step(
            1,
            "Idea",
            "There's no IDEA.md yet.",
            "Ask what they want to build, and write it down in their words.",
            "interview",
        ),
    ),
    (
        _before_the_interview,
        Step(
            2,
            "Interview",
            "IDEA.md has no interview answers yet.",
            "Ask up to two rounds of questions, then play the answers back for a yes.",
            "interview",
        ),
    ),
    (
        _without("DECISIONS.md"),
        Step(
            3,
            "Decide",
            "There's no DECISIONS.md yet.",
            "Make the decision sheet, and wait for their picks and a yes.",
            "decide",
        ),
    ),
    (
        _without("SPEC.md"),
        Step(
            4,
            "Spec",
            "There's no SPEC.md yet.",
            "Write the full, wide spec.",
            "write-spec",
        ),
    ),
    (
        _without("SCOPE.md"),
        Step(
            5,
            "Scope",
            "There's no SCOPE.md yet.",
            "Make the scope slider, and wait for their stops and a yes.",
            "scope-slider",
        ),
    ),
    (
        lambda found: not found.has_repo,
        Step(
            6,
            "Repo",
            "The scope is set and no repo holds the plan yet.",
            "Ask for a yes, then set up the repo and its first pull request.",
            "repo-setup",
        ),
    ),
)
_AFTER_THE_REPO = Step(
    7,
    "Epic",
    "The scope is set and there's a repo. Files can't show what's been filed.",
    "Look at the repo's issues on GitHub. If there are none, plan the epic and ask "
    "for a yes. If there are some, carry on with them.",
    "file-epic",
)


def name_the_step(found: Found) -> Step:
    """Return the first step that isn't finished."""
    return next((step for matches, step in _PATH if matches(found)), _AFTER_THE_REPO)
