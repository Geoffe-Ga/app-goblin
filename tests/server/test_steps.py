"""A small state always leads to the same step."""

import pytest

from app_goblin.steps import NextStep, PlanningFile, State, next_step

PLANNED: tuple[PlanningFile, ...] = ("IDEA.md", "DECISIONS.md", "SPEC.md", "SCOPE.md")
DESIGNED: tuple[PlanningFile, ...] = (*PLANNED, "DESIGN.md")


@pytest.mark.parametrize(
    ("state", "step"),
    [
        (State(), "Idea"),
        (State(planning_files=["IDEA.md"]), "Interview"),
        (State(planning_files=["IDEA.md"], interview_done=True), "Decide"),
        (State(planning_files=list(PLANNED[:2])), "Spec"),
        (State(planning_files=list(PLANNED[:3])), "Scope"),
        (State(planning_files=list(PLANNED)), "Repo"),
        (State(planning_files=list(PLANNED), main_branch="green"), "Epic"),
        (
            State(planning_files=list(PLANNED), main_branch="green", issues="open"),
            "Build",
        ),
        (
            State(planning_files=list(PLANNED), main_branch="green", issues="closed"),
            "Look",
        ),
        (
            State(planning_files=list(DESIGNED), main_branch="green", issues="closed"),
            "Launch",
        ),
        (
            State(
                planning_files=list(DESIGNED),
                main_branch="green",
                issues="closed",
                launched=True,
            ),
            "Use",
        ),
    ],
)
def test_names_the_step(state: State, step: str) -> None:
    """Each step of the path follows from what the last one left behind."""
    assert next_step(state).step == step


def test_a_red_main_branch_comes_before_everything() -> None:
    """Nothing can merge onto it, so it outranks the open pull request."""
    state = State(main_branch="red", open_pull_request=True, issues="open")

    assert next_step(state) == NextStep(
        step="Red main branch", why="The main branch fails its checks."
    )


def test_an_open_pull_request_comes_before_the_next_issue() -> None:
    """Work that's started gets finished first."""
    state = State(
        planning_files=list(PLANNED),
        main_branch="green",
        open_pull_request=True,
        issues="open",
    )

    assert next_step(state) == NextStep(
        step="Open pull request", why="A pull request is waiting."
    )


def test_a_new_issue_after_launch_is_built() -> None:
    """A launched app still gets its fixes."""
    state = State(
        planning_files=list(DESIGNED),
        main_branch="green",
        issues="open",
        launched=True,
    )

    assert next_step(state).step == "Build"
