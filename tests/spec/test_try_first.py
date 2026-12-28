"""What could sink the plan gets a small try before anything is built on it."""

from goblin.state.steps import Found, name_the_step

from tests.spec.conftest import SKILL

PLAN = frozenset({"IDEA.md", "DECISIONS.md", "SPEC.md", "SCOPE.md"})


def test_the_spec_skill_ends_on_the_tries() -> None:
    """They come after the yes, so nobody tries what gets cut."""
    page = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    *_, last = page.split("\n## ")

    assert last.startswith("9. Try what could sink the plan")
    assert "After their yes and before a repo is set up" in last
    assert "(references/try-first.md)" in last


def test_a_try_says_what_passes_before_it_runs() -> None:
    """Whoever sees the result first can talk themselves into a pass."""
    page = (SKILL / "references/try-first.md").read_text(encoding="utf-8")
    _, _, before = page.partition("## Before you try")
    before, _, after = before.partition("## Afterwards")

    for line in ("Rests on it", "The try", "It passes when", "If it doesn't", "Result"):
        assert f"- **{line}:** " in before
    assert "waits for their yes" in before
    assert "ask for the `scope` yes again" in after


def test_a_chat_that_comes_back_hears_of_the_tries() -> None:
    """The scope is done then, and the next step would pass over them."""
    step = name_the_step(Found(PLAN, interview_done=True))

    assert step.step == "Repo"
    assert step.next.startswith("Without a TRIES.md, first look for what could sink")
    assert "write-spec's references/try-first.md" in step.next
    assert "the yes to set up the repo" in step.next


def test_nothing_to_try_is_written_down_too() -> None:
    """Without it, every chat that comes back would look at the plan again."""
    page = (SKILL / "references/try-first.md").read_text(encoding="utf-8")
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    setup = (SKILL.parent / "repo-setup/SKILL.md").read_text(encoding="utf-8")

    assert "# What we tried first\n\nNothing needed a try.\n" in page
    assert "say so in a line, put it in `TRIES.md` and go on" in skill
    assert "(../write-spec/references/try-first.md)" in setup
