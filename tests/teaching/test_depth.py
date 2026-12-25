"""The person says how much is explained, and the next stop goes by it."""

import json
import re
from pathlib import Path

import depth
import next_idea
import pytest
from goblin.state.depth import FORMS, WARNINGS, Depth
from goblin.teaching.ideas import read_ideas
from goblin.teaching.record import RECORD_FILE

PAGE = Path(__file__).parents[2] / "plugin" / "references" / "teaching.md"


def choose(app: Path, chosen: str) -> int:
    """Set the depth the way the skill does."""
    return depth.main([chosen, "--folder", str(app)])


def test_just_build_makes_the_next_stop_one_line_and_a_question(app: Path) -> None:
    """The idea stays unused, so it can still come up later."""
    next_idea.write_stop(app, "decisions")

    choose(app, "build")

    told = next_idea.write_stop(app, "scope")
    assert told == (
        "Just build: Write this stop as one line and a question. The line holds your "
        "pick, the reason and the best case against it. Don't ask which way they lean. "
        "Give every warning in full, above the question.\n\n"
        "No new idea for this stop. Go on without one."
    )


def test_the_explanations_can_come_back(app: Path) -> None:
    """An idea that "Just build" left out isn't lost."""
    first = read_ideas("scope")[0]
    choose(app, "build")
    next_idea.write_stop(app, "scope")

    choose(app, "teach")

    told = next_idea.write_stop(app, "scope")
    assert told.startswith("Teach me: ")
    assert f"# {first.title}\n" in told


def test_brief_me_keeps_the_idea_and_shortens_it(app: Path) -> None:
    """It's less of the same, and nothing is left out."""
    choose(app, "brief")

    told = next_idea.write_stop(app, "scope")

    assert told.startswith("Brief me: ")
    assert "four parts" in told
    assert told.endswith(FORMS[Depth.BRIEF].idea)
    assert "one sentence" in FORMS[Depth.BRIEF].idea


def test_someone_who_chose_nothing_is_taught_and_told_once(app: Path) -> None:
    """Nobody can ask for a shorter stop if they don't know there is one."""
    first, second = (next_idea.write_stop(app, stop) for stop in ("scope", "setup"))

    assert first.startswith("Teach me: ")
    assert next_idea.OFFER in first
    assert second.startswith("Teach me: ")
    assert next_idea.OFFER not in second


@pytest.mark.parametrize("chosen", [each.value for each in Depth])
def test_every_depth_keeps_the_warnings_whole(
    app: Path, chosen: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Someone in a hurry needs a warning as much as anyone."""
    assert choose(app, chosen) == 0

    said = capsys.readouterr().out
    told = next_idea.write_stop(app, "launch")
    assert said.startswith(f"From the next stop on. {FORMS[Depth(chosen)].asked_with}:")
    assert WARNINGS in said
    assert WARNINGS in told
    # They found the setting by themselves, so there's no need to tell them.
    assert next_idea.OFFER not in told


def test_the_record_holds_the_setting_and_no_score(app: Path, record: Path) -> None:
    """The setting is what they asked for, and says nothing about what they know."""
    next_idea.write_stop(app, "design")
    choose(app, "teach")
    choose(app, "build")

    (idea,) = read_ideas("design")
    assert json.loads(record.read_bytes()) == {
        "ideas": [{"stop": "design", "idea": idea.title}],
        "depth": "build",
    }


@pytest.mark.parametrize("held", ['{"depth": "deep"}', '{"depth": []}', "nonsense"])
def test_a_damaged_setting_is_named_and_left_alone(
    app: Path, record: Path, held: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Guessing a depth would explain too much or too little without a word."""
    record.write_text(held, encoding="utf-8")

    codes = [choose(app, "build"), next_idea.main(["scope", "--folder", str(app)])]

    told = capsys.readouterr()
    assert (codes, told.out) == ([1, 1], "")
    assert told.err.count(f"{RECORD_FILE} is damaged.") == len(codes)
    assert record.read_text(encoding="utf-8") == held


def test_the_page_and_the_scripts_agree() -> None:
    """The page names what people say, and the choices the script takes."""
    text = PAGE.read_text(encoding="utf-8")
    (chosen,) = re.findall(r'depth\.py" (\w+) --folder', text)
    (named,) = re.findall(r"^The choices are (.*?)\. ", text, re.MULTILINE)

    assert chosen in {each.value for each in Depth}
    assert re.findall(r"`(\w+)`", named) == [each.value for each in Depth]
    assert [
        form.asked_with for form in FORMS.values() if f'"{form.asked_with}"' not in text
    ] == []
    assert "**Warnings stay in full at every depth.**" in text
