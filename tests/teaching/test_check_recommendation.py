"""No recommendation goes out without the case against it."""

import re
from pathlib import Path

import check_recommendation
import pytest

PLUGIN = Path(__file__).parents[2] / "plugin"
PAGE = PLUGIN / "references" / "teaching.md"
WHOLE = """\
**My pick:** Keep the bookings in Postgres.
**Why:** Two people can book at once.
**The best case against it:** It's one more thing to run.
**What would change my mind:** Only you add bookings.

Shall I go with it?
"""
PICK_ONLY = "**My pick:** Send the reminders by email.\n"


def problems(text: str) -> list[str]:
    """Return everything the check names."""
    return [*check_recommendation.find_problems(text)]


def test_a_whole_recommendation_passes() -> None:
    """The goblin would add words for nothing if a good one failed."""
    assert not problems(WHOLE)


@pytest.mark.parametrize("name", check_recommendation.PARTS[1:])
def test_a_missing_part_is_named(name: str) -> None:
    """The case against is the one that's easy to forget."""
    without = "\n".join(
        line for line in WHOLE.splitlines() if not line.startswith(f"**{name}:**")
    )

    assert problems(without) == [f"Recommendation 1 doesn't say **{name}:**."]


@pytest.mark.parametrize("words", ["", " None.", " N/A", " *TBD*", " <!-- think -->"])
def test_words_that_only_fill_the_place_are_no_case(words: str) -> None:
    """The question under an empty part mustn't pass for its words either."""
    empty = re.sub(r"(against it:\*\*).*", rf"\1{words}", WHOLE)

    assert problems(empty) == [
        "Recommendation 1 doesn't say **The best case against it:**."
    ]


def test_a_case_against_can_open_with_no() -> None:
    """A real drawback is often something the app won't have."""
    short = WHOLE.replace("It's one more thing to run.", "No bookings while offline.")

    assert not problems(short)


def test_the_reason_again_is_no_case_against() -> None:
    """Copying a line is the quickest way past a check."""
    twice = WHOLE.replace("It's one more thing to run.", "Two people can book at once.")

    assert problems(twice) == [
        "Recommendation 1 gives its reason as the case against it."
    ]


def test_each_recommendation_is_checked() -> None:
    """A good one mustn't cover for the next."""
    named = problems(WHOLE + PICK_ONLY)

    assert named == [
        "Recommendation 2 doesn't say **Why:**.",
        "Recommendation 2 doesn't say **The best case against it:**.",
        "Recommendation 2 doesn't say **What would change my mind:**.",
    ]


def test_a_reason_with_no_pick_is_named() -> None:
    """A person can't weigh a reason for something that isn't said."""
    without = WHOLE.partition("\n")[2]

    assert problems(without) == ["Recommendation 1 doesn't say **My pick:**."]


def test_a_plain_opinion_is_no_recommendation() -> None:
    """A pick in a loose sentence is how a case against gets left out."""
    assert problems("I'd use Postgres. Why: it's good.") == [
        "There's no recommendation here. Start it with **My pick:**."
    ]


def test_small_differences_in_form_dont_count() -> None:
    """The check is about what's said, and not about where a colon stands."""
    listed = "\r\n".join(
        f"- {line.replace(':**', '**:').replace('My pick', 'my pick')}"
        for line in WHOLE.splitlines()
        if line
    )

    assert not problems(listed)


def test_the_command_says_when_nothing_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A passed check still leaves the choice with the person."""
    draft = tmp_path / "draft.md"
    draft.write_text(WHOLE, encoding="utf-8")

    code = check_recommendation.main([str(draft)])

    assert code == 0
    assert capsys.readouterr().out == (
        "Nothing is missing. Leave the choice with them.\n"
    )


def test_the_command_fails_a_pick_with_nothing_else(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whoever runs it reads each gap on a line of its own."""
    draft = tmp_path / "draft.md"
    draft.write_text(PICK_ONLY, encoding="utf-8")

    code = check_recommendation.main([str(draft)])

    told = capsys.readouterr()
    assert (code, told.out) == (1, "")
    assert told.err.splitlines() == problems(PICK_ONLY)


def test_a_file_that_isnt_there_is_no_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A mistyped name would otherwise look like a checked draft."""
    code = check_recommendation.main([str(tmp_path / "gone.md")])

    assert code == 1
    assert "gone.md" in capsys.readouterr().err


def test_the_example_on_the_page_passes_its_own_check() -> None:
    """People copy the example, whatever the rules around it say."""
    (example,) = re.findall(
        r"```markdown\n(.*?)```", PAGE.read_text(encoding="utf-8"), re.DOTALL
    )

    assert not problems(example)
    assert len(check_recommendation.read_recommendations(example)) == 1


def test_the_page_explains_every_part() -> None:
    """A part nobody explains gets filled with anything."""
    text = PAGE.read_text(encoding="utf-8")

    assert [
        name for name in check_recommendation.PARTS if f"- **{name}:** " not in text
    ] == []


def test_the_way_in_points_to_the_page() -> None:
    """Nobody would follow a page that no skill names."""
    start = PLUGIN / "skills" / "start" / "SKILL.md"

    assert "](../../references/teaching.md)" in start.read_text(encoding="utf-8")
