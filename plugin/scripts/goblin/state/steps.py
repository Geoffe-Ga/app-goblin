"""Name the step an app is on, from its planning files.

The path is the table in docs/goblin/SPEC.md. Files alone can tell the first
seven steps apart. The later ones depend on the issues on GitHub. A half-built
app has a start of its own.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Literal

Issues = Literal["unread", "none", "open", "closed"]


@dataclass(frozen=True)
class Found:
    """What a look at a folder or a repo turned up."""

    files: frozenset[str] = frozenset()
    interview_done: bool = False
    has_repo: bool = False
    half_built: bool = False
    answers_wait: bool = False
    sensitive: str | None = None
    issues: Issues = "unread"
    picks_wait: bool = False
    # How far the clean-up of a rescued app is. A new app has none.
    clean_up: Issues = "unread"
    # The plan is in a folder, and the repo went past its first pull request without it.
    apart: bool = False


@dataclass(frozen=True)
class Step:
    """One step of the path, the fact that puts an app there, and what to do.

    The skill is the one that does the step. It may not be written yet. Two steps
    have no number in the spec: the rescue, and the launch.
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


def has_picks(found: Found) -> bool:
    """Say whether the person chose anything in DECISIONS.md."""
    return "DECISIONS.md" in found.files and not found.picks_wait


def _before_the_picks(found: Found) -> bool:
    """Match an app whose decisions nobody has made, unless its spec went ahead."""
    return found.picks_wait and "SPEC.md" not in found.files


def _before_the_interview(found: Found) -> bool:
    """Match an app with neither answers nor the decisions that follow them."""
    return not (found.interview_done or has_picks(found))


RESCUE = "Rescue"

# The first fact that's true decides.
_PATH: tuple[tuple[Callable[[Found], bool], Step], ...] = (
    (
        lambda found: found.half_built and found.clean_up == "open",
        Step(
            None,
            RESCUE,
            "The clean-up of this app is under way.",
            "Build its next issue. The behavior tests may be added to and not changed.",
            "drain-lane",
        ),
    ),
    (
        lambda found: found.half_built and found.clean_up == "closed",
        Step(
            None,
            RESCUE,
            "The clean-up is finished, and new features have no plan yet.",
            "Bring the app onto the main path, from what it does today.",
            "rescue-repair",
        ),
    ),
    (
        lambda found: found.half_built,
        Step(
            None,
            RESCUE,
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
        lambda found: _before_the_interview(found) and found.answers_wait,
        Step(
            2,
            "Interview",
            "The answers in IDEA.md wait for a yes.",
            "Play them back as they are, and ask nothing again before that.",
            "interview",
        ),
    ),
    (
        _before_the_interview,
        Step(
            2,
            "Interview",
            "IDEA.md has no interview answers yet.",
            "Ask the first question that's still open, one at a time, then play the "
            "answers back for a yes.",
            "interview",
        ),
    ),
    (
        _without("DECISIONS.md"),
        Step(
            3,
            "Decide",
            "There's no DECISIONS.md yet.",
            'Unless they said "Just build", ask which way they lean on each choice '
            "that's hard to undo, before they see a pick. Then make the decision "
            "sheet, and wait for their picks and a yes.",
            "decide",
        ),
    ),
    (
        _before_the_picks,
        Step(
            3,
            "Decide",
            "DECISIONS.md has none of the person's picks yet.",
            "Show them the decision sheet, or make it if there's none, and wait for "
            "their picks. If nothing is worth a sheet, tell them so, show them the "
            "choices in DECISIONS.md and go on to the spec after their yes.",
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
            "Without a TRIES.md, first look for what could sink the plan, as "
            "write-spec's references/try-first.md says. Then ask for the yes to set up "
            "the repo, and make it with its first pull request.",
            "repo-setup",
        ),
    ),
    (
        lambda found: found.issues == "unread",
        Step(
            7,
            "Epic",
            "The scope is set and there's a repo. Files can't show what's been filed.",
            "Look at the repo's issues on GitHub. If there are none, plan the epic and "
            "ask for a yes. If there are some, carry on with them.",
            "file-epic",
        ),
    ),
    (
        lambda found: found.issues == "none" and found.apart,
        Step(
            7,
            "Epic",
            "The plan waits in a folder, pull requests were merged without it, and no "
            "issue is filed.",
            "Write no more code yet. If the plan can go in the repo, bring it in with "
            "the repo-setup skill. If it has to stay out, plan the epic from the "
            "folder and file it after a yes, as the file-epic skill says.",
            "file-epic",
        ),
    ),
    (
        lambda found: found.issues == "none",
        Step(
            7,
            "Epic",
            "The repo is ready and has no issues yet.",
            "Plan the epic, show the whole list, and file it after a yes.",
            "file-epic",
        ),
    ),
    (
        lambda found: found.issues == "open",
        Step(
            8,
            "Build",
            "Issues are open.",
            "Build the next issue in the epic's order, one pull request at a time.",
            "drain-lane",
        ),
    ),
    (
        _without("DESIGN.md"),
        Step(
            9,
            "Look",
            "Every issue is closed and there's no DESIGN.md yet.",
            "Show live samples of each design option, and wait for their picks and a "
            "yes.",
            "decide-design",
        ),
    ),
    (
        _without("LAUNCH.md"),
        Step(
            None,
            "Launch",
            "The app is built and designed, and there's no LAUNCH.md yet.",
            "Have them try the live app on a phone with made-up data, then ask for a "
            "yes.",
            "go-live",
        ),
    ),
)
_LIVE = Step(
    10,
    "Use",
    "The app is launched and no issue is open.",
    "Ask how it's going in real use, and turn what's wrong into issues.",
    "flare",
)
# Each step once, in the order that an app takes them.
STEPS = (*dict.fromkeys(step.step for _, step in _PATH), _LIVE.step)
STEP_NAMES = frozenset(STEPS)


def name_the_step(found: Found) -> Step:
    """Return the first step that isn't finished."""
    return next((step for matches, step in _PATH if matches(found)), _LIVE)
