"""Work out which step of the path a new app is on.

The path is the table in docs/goblin/SPEC.md. This says where an app stands and
why. What to do there is the plugin's business.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PlanningFile = Literal["IDEA.md", "DECISIONS.md", "SPEC.md", "SCOPE.md", "DESIGN.md"]


class State(BaseModel):
    """Where a new app stands. It has no room for names, code or free text."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    planning_files: list[PlanningFile] = Field(
        default=[], description="The planning files that exist."
    )
    interview_done: bool = Field(
        default=False, description="IDEA.md holds the interview's answers."
    )
    main_branch: Literal["missing", "red", "green"] = Field(
        default="missing",
        description="Whether main passes its checks, or missing before there's a repo.",
    )
    open_pull_request: bool = Field(
        default=False, description="A pull request is open."
    )
    issues: Literal["none", "open", "closed"] = Field(
        default="none",
        description="None filed yet, at least one open, or every one closed.",
    )
    launched: bool = Field(default=False, description="Real people can use the app.")


@dataclass(frozen=True)
class NextStep:
    """The step an app is on, and the fact that puts it there."""

    step: str
    why: str


def _without(name: PlanningFile) -> Callable[[State], bool]:
    """Match an app that doesn't have this planning file yet."""
    return lambda state: name not in state.planning_files


def _before_the_interview(state: State) -> bool:
    """Match an app with neither answers nor the decisions that follow them."""
    return not state.interview_done and "DECISIONS.md" not in state.planning_files


# The first fact that's true decides. Started work comes before new work.
_PATH: tuple[tuple[Callable[[State], bool], NextStep], ...] = (
    (
        lambda state: state.main_branch == "red",
        NextStep("Red main branch", "The main branch fails its checks."),
    ),
    (
        lambda state: state.open_pull_request,
        NextStep("Open pull request", "A pull request is waiting."),
    ),
    (_without("IDEA.md"), NextStep("Idea", "There's no IDEA.md yet.")),
    (
        _before_the_interview,
        NextStep("Interview", "IDEA.md has no interview answers yet."),
    ),
    (_without("DECISIONS.md"), NextStep("Decide", "There's no DECISIONS.md yet.")),
    (_without("SPEC.md"), NextStep("Spec", "There's no SPEC.md yet.")),
    (_without("SCOPE.md"), NextStep("Scope", "There's no SCOPE.md yet.")),
    (
        lambda state: state.main_branch == "missing",
        NextStep("Repo", "The scope is set and there's no repo yet."),
    ),
    (
        lambda state: state.issues == "none",
        NextStep("Epic", "The repo is ready and has no issues yet."),
    ),
    (lambda state: state.issues == "open", NextStep("Build", "Issues are open.")),
    (
        _without("DESIGN.md"),
        NextStep("Look", "Every issue is closed and there's no DESIGN.md yet."),
    ),
    (
        lambda state: not state.launched,
        NextStep("Launch", "The app is built and designed, and not launched yet."),
    ),
)


def next_step(state: State) -> NextStep:
    """Name the step a new app is on, and the fact that puts it there."""
    for matches, step in _PATH:
        if matches(state):
            return step
    return NextStep("Use", "The app is launched and no issue is open.")
