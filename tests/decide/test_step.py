"""An app stays on the Decide step until the person has chosen something."""

import json
from pathlib import Path

import pytest
from goblin.state.look import look_in_folder
from goblin.state.repair import repair
from goblin.state.steps import Found, name_the_step

from tests.decide.salon import ANSWERS, SHEET, apply, block, page_of
from tests.decide.test_defaults import add
from tests.github import conftest
from tests.github.fake import FakeGitHub
from tests.state.apps import IDEA, INTERVIEWED, ask, put_on_github

fake = conftest.fake_github
SKIPPED = [
    {"id": each["id"], "status": "open", "choice": [], "other": "", "notes": ""}
    for each in ANSWERS
]


@pytest.fixture(name="planned")
def plan(app: Path) -> Path:
    """Agree on what the salon's app is for, and list one small choice."""
    (app / "docs/goblin/IDEA.md").write_text(INTERVIEWED, encoding="utf-8")
    add(app)
    return app


def test_the_step_asks_for_their_lean_before_the_sheet() -> None:
    """The step is read without the skill too, and "Just build" wants no question."""
    step = name_the_step(Found(frozenset({"IDEA.md"}), interview_done=True))

    assert step.next.startswith('Unless they said "Just build", ask which way')


def skip_everything(app: Path) -> None:
    """Paste a block where every question was left open."""
    lines = [
        f"{number}. **{each['title']}** (`{each['id']}`): no answer"
        for number, each in enumerate(SHEET["decisions"], 1)
    ]
    data = json.dumps({"sheet": SHEET["id"], "answers": SKIPPED}, indent=2)
    start = f"<!-- decide-answers sheet={SHEET['id']} -->"
    assert apply(app, "\n".join([start, *lines, "```json", data, "```"])) == 0


def name_step(app: Path, capsys: pytest.CaptureFixture[str]) -> object:
    """Return the step that a new session would find."""
    capsys.readouterr()
    return ask(capsys, "--folder", str(app))["step"]


def test_only_an_answer_finishes_the_step(
    planned: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The goblin's own choices, and a sheet they skipped, aren't theirs."""
    assert name_step(planned, capsys) == "Decide"
    skip_everything(planned)
    assert name_step(planned, capsys) == "Decide"
    assert apply(planned, block()) == 0
    assert name_step(planned, capsys) == "Spec"


def test_a_repo_says_the_same(
    planned: Path,
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Another chat may only have the repo to go by."""
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    page = page_of(planned).read_text(encoding="utf-8")
    put_on_github(fake, {"IDEA.md": INTERVIEWED, "DECISIONS.md": page})
    capsys.readouterr()

    answer = ask(capsys, "--repo", "o/r", api=fake.url)

    assert answer["why"] == "DECISIONS.md has none of the person's picks yet."


def test_a_question_for_later_is_an_answer(
    planned: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They looked at the sheet and chose to wait."""
    skip_everything(planned)
    page = page_of(planned)
    later = page.read_text(encoding="utf-8").replace(
        "**Not settled: no answer** (`payments`)",
        "**Not settled: At the desk for now** (`payments`)",
    )
    page.write_text(later.replace("\n", "\r\n"), encoding="utf-8", newline="")

    assert name_step(planned, capsys) == "Spec"


def test_an_empty_line_on_top_is_not_theirs(
    planned: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The title alone says nothing."""
    page = page_of(planned)
    page.write_text(f"\n{page.read_text(encoding='utf-8')}", encoding="utf-8")

    assert name_step(planned, capsys) == "Decide"


def test_words_of_their_own_count_too(
    planned: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody has to use a sheet to decide something."""
    with page_of(planned).open("a", encoding="utf-8") as page:
        page.write("\nWe keep the bookings on paper as well.\n")

    assert name_step(planned, capsys) == "Spec"


def test_a_spec_that_went_ahead_is_not_taken_back(
    planned: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Some apps have nothing that's worth a sheet."""
    (planned / "docs/goblin/SPEC.md").write_text("x", encoding="utf-8")

    assert name_step(planned, capsys) == "Scope"


def test_listed_choices_do_not_stand_in_for_the_interview(
    planned: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The questions come before the choices."""
    (planned / "docs/goblin/IDEA.md").write_text(IDEA, encoding="utf-8")

    assert name_step(planned, capsys) == "Interview"


def test_a_repair_does_not_ask_for_a_yes_that_never_was(planned: Path) -> None:
    """Nobody has seen the sheet, so there was nothing to agree to."""
    (planned / "docs/goblin/state.json").write_text("{", encoding="utf-8")

    repaired = repair(planned, look_in_folder(planned))

    assert repaired is not None
    assert repaired.lost == ("interview",)
