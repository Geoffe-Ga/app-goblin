"""Each stop explains one idea, and no idea comes up twice."""

import json
import re
from pathlib import Path

import next_idea
import pytest
from goblin.approvals.store import COVERS
from goblin.teaching.ideas import IDEAS, read_ideas
from goblin.teaching.parts import read_parts, says_something
from goblin.teaching.record import RECORD_FILE

PAGE = IDEAS.parent / "teaching.md"
TIE = "Tie it to their app"
MOST_WORDS = 70


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app that has a planning folder and nothing in it."""
    (tmp_path / "docs" / "goblin").mkdir(parents=True)
    return tmp_path


@pytest.fixture(name="record")
def record_path(app: Path) -> Path:
    """Return where the app's record goes."""
    return app / "docs" / "goblin" / RECORD_FILE


def title(told: str) -> str:
    """Return the title of the idea that was printed."""
    return told.partition("\n")[0].removeprefix("# ")


def test_a_stop_gets_its_first_idea(app: Path) -> None:
    """It says what the idea is and how to make it theirs."""
    first = read_ideas("scope")[0]

    told = next_idea.next_idea(app, "scope")

    assert title(told) == first.title
    assert told.count("\n# ") == 0
    assert first.words in told
    assert told.endswith("with their app in them.")


def test_a_corrected_stop_gets_no_second_idea(app: Path) -> None:
    """A correction shows the same stop again, and one idea is enough for it."""
    next_idea.next_idea(app, "scope")

    assert next_idea.next_idea(app, "scope") == next_idea.NOTHING
    assert next_idea.next_idea(app, "scope") == next_idea.NOTHING


def test_the_same_idea_is_never_taught_twice(app: Path) -> None:
    """Coming back to a stop brings a new idea, until there's none left."""
    told = [next_idea.next_idea(app, stop) for stop in ("scope", "epic") * 3]
    ideas = [title(each) for each in told if each != next_idea.NOTHING]

    assert ideas == [
        each.title
        for pair in zip(read_ideas("scope"), read_ideas("epic"), strict=True)
        for each in pair
    ]
    assert told[-2:] == [next_idea.NOTHING] * 2


def test_the_record_holds_the_ideas_and_nothing_about_the_person(
    app: Path, record: Path
) -> None:
    """Nobody is scored, so there's no date, count or grade to find."""
    next_idea.next_idea(app, "design")

    (idea,) = read_ideas("design")
    assert json.loads(record.read_bytes()) == {
        "ideas": [{"stop": "design", "idea": idea.title}]
    }
    assert [path.name for path in record.parent.iterdir()] == [RECORD_FILE]


def test_what_else_the_record_holds_stays(app: Path, record: Path) -> None:
    """A newer version of App Goblin can keep more in it."""
    record.write_text('{"later": 1}', encoding="utf-8")

    next_idea.next_idea(app, "design")

    assert json.loads(record.read_bytes())["later"] == 1


@pytest.mark.parametrize(
    "held", ["", "[]", "7", '{"ideas": 7}', '{"ideas": ["x"]}', '{"ideas": [{}]}']
)
def test_a_damaged_record_is_left_alone(
    app: Path, record: Path, held: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Writing over it would lose what they've had."""
    record.write_text(held, encoding="utf-8")

    code = next_idea.main(["scope", "--folder", str(app)])

    told = capsys.readouterr()
    assert (code, told.out) == (1, "")
    assert told.err.startswith(f"{RECORD_FILE} is damaged.")
    assert record.read_text(encoding="utf-8") == held


def test_an_app_with_no_plan_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A new folder there could hide a plan that lies loose beside it."""
    code = next_idea.main(["scope", "--folder", str(tmp_path)])

    assert code == 1
    assert "There's no docs/goblin in" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_the_command_prints_the_idea(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The skill reads it from there."""
    code = next_idea.main(["launch", "--folder", str(app)])

    assert code == 0
    assert title(capsys.readouterr().out) == read_ideas("launch")[0].title


def test_every_stop_has_a_page_and_every_page_a_stop() -> None:
    """A stop with no page would end in an error, and a loose page is never read."""
    assert {path.name for path in IDEAS.iterdir()} == {f"{stop}.md" for stop in COVERS}


@pytest.mark.parametrize("stop", COVERS)
def test_every_idea_is_short_and_ends_in_their_app(stop: str) -> None:
    """A long idea gets skipped, and a loose one gets forgotten."""
    ideas = read_ideas(stop)

    assert ideas
    for idea in ideas:
        why, _, _ = idea.words.partition(f"**{TIE}:**")
        ((_, tie),) = read_parts(idea.words, (TIE,))
        assert 0 < len(why.split()) <= MOST_WORDS
        assert says_something(tie)


def test_no_two_ideas_share_a_title() -> None:
    """The record goes by the title."""
    titles = [idea.title for stop in COVERS for idea in read_ideas(stop)]

    assert len(titles) == len({*titles})


def test_the_command_on_the_page_is_one_the_script_takes(app: Path) -> None:
    """A renamed stop or option would end every lesson."""
    (command,) = re.findall(r'next_idea\.py" (.*)', PAGE.read_text(encoding="utf-8"))

    code = next_idea.main(command.replace("path/to/the/app", str(app)).split())

    assert code == 0
