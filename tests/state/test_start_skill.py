"""The start skill is the way in, and names only what the plugin has."""

import json
import re
from pathlib import Path

import packs
import pytest
import session_start
import yaml
from goblin.state.handoff import read_note

PLUGIN = Path(__file__).parents[2] / "plugin"
SKILL = PLUGIN / "skills" / "start" / "SKILL.md"
# What people say to get here. A wording that goes missing stops working.
WAYS_IN = (
    "build me an app",
    "I have an idea for an app",
    "where were we",
    "what's next for my app",
    "carry on with my app",
    "fix this half-built app",
)


@pytest.fixture(name="description")
def read_description() -> str:
    """Return what Claude reads when it decides whether to use the skill."""
    _, frontmatter, _ = SKILL.read_text(encoding="utf-8").split("---\n", 2)
    return str(yaml.safe_load(frontmatter)["description"])


@pytest.mark.parametrize("words", WAYS_IN)
def test_every_way_of_asking_is_in_the_description(
    description: str, words: str
) -> None:
    """Claude picks a skill by its description and nothing else."""
    assert f'"{words}"' in description


def test_the_description_opens_on_its_trigger_words(description: str) -> None:
    """A long list of skills is cut from the end, so the triggers come first."""
    assert description.startswith("Use when someone says ")
    assert "Do NOT use for a question that starts no work" in description


def test_the_start_line_and_the_skill_agree(description: str) -> None:
    """What a new session is told to say has to work."""
    told = re.findall(r'"([^"]+)"', session_start.greeting(PLUGIN))

    assert told
    assert [words for words in told if f'"{words}"' not in description] == []


def test_the_kinds_it_names_are_labeled_that_way() -> None:
    """A chat that can't run the script goes by the skill's own words."""
    text = SKILL.read_text(encoding="utf-8")
    labels = {kind: packs.load(kind).label for kind in packs.kinds()}

    assert "can build a web app, and no app of that kind has gone from idea" in text
    assert labels.pop("web-app") == packs.EXPERIMENTAL
    assert "It can only plan every other kind so far" in text
    assert {*labels.values()} == {packs.NOT_YET}


def test_every_page_the_skill_points_to_exists() -> None:
    """A link that leads nowhere would leave out a rule."""
    links = re.findall(r"\]\(([^)]+)\)", SKILL.read_text(encoding="utf-8"))

    assert links
    assert [link for link in links if not (SKILL.parent / link).is_file()] == []


def test_sensitive_data_is_carried_into_every_step() -> None:
    """What the person chose in the interview would be forgotten by launch day."""
    carry_on = SKILL.read_text(encoding="utf-8").partition("## 3. Carry on")[2]
    (rule,) = re.findall(r"^- \*\*`sensitive` has words:.*$", carry_on, re.MULTILINE)

    assert "name it in the decision sheet and the spec" in rule
    assert "Before any real person's data goes in" in rule
    assert "If it exits with 3, the interview isn't agreed to yet" in rule
    assert "Either way, use made-up people only" in rule
    assert '/scripts/interview.py" advice --folder' in carry_on


def test_a_new_app_hears_its_limits_before_the_plan_goes_on() -> None:
    """Nobody should find out halfway that their kind of app can't be built."""
    carry_on = SKILL.read_text(encoding="utf-8").partition("## 3. Carry on")[2]
    paragraph, _, after = carry_on.partition('/scripts/packs.py" show ')

    assert "**A new app**" in paragraph
    assert "before you plan further" in paragraph
    # A real kind here would be run as it stands, whatever they want to build.
    assert after.startswith("KIND\n")


def test_the_limits_share_a_message_with_a_product_that_does_it() -> None:
    """Both ask whether to go on, and nobody should answer that twice."""
    text = SKILL.read_text(encoding="utf-8")

    assert "a product that already does the whole job goes in the same message" in text
    assert "part 2 of that skill" in text


def test_the_interviews_own_command_is_named_with_the_others() -> None:
    """The general one can't open the step after the interview."""
    (rule,) = re.findall(
        r"^- \*\*`record`\*\*.*$", SKILL.read_text(encoding="utf-8"), re.MULTILINE
    )

    assert "`interview.py yes`" in rule


def test_the_example_of_a_note_would_be_saved() -> None:
    """Claude copies the shape that the skill shows."""
    examples = re.findall(
        r"^```json\n(.+?)^```",
        SKILL.read_text(encoding="utf-8"),
        re.DOTALL | re.MULTILINE,
    )

    assert [read_note(json.loads(example)).next for example in examples] == [
        "Build #13 with a failing test first."
    ]
