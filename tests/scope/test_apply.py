"""The choices from the slider become the plan, and nothing else does."""

import json
from pathlib import Path

import pytest
import spec
from goblin.spec.data import read_spec

from tests.scope.conftest import apply, data, page

SLIDER = Path(__file__).parents[2] / "plugin/skills/scope-slider/assets/template.html"
FILES = ("SPEC.md", "SCOPE.md", "scope.json")


def test_the_plan_holds_only_the_chosen_sizes(app: Path, brief: str) -> None:
    """A size holds the smaller ones. The bigger ones are cut."""
    assert apply(app, brief) == 0

    plan, _, cuts = page(app, "SPEC.md").partition("\n\n## Not in this version\n\n")
    assert plan.startswith("# Choir Songbook: the spec\n\n**This is the plan.** ")
    assert "about 8 pieces of work in all." in plan
    assert (
        "\n\n## The song list\n\n"
        "**Lean, about 4 pieces of work.** "
        "Asked for: “all our sheet music in one place”. "
        "Lean is enough for that. Its ID is `songs`.\n\n"
        "- Everyone opens one page with links to the sheet music.\n"
        "- The leader adds and removes songs.\n\n"
        "**Done means:**\n\n"
        "- A singer opens a song from a phone.\n"
        "- A removed song is gone for everyone.\n\n"
        "**What this leaves open:** Two songs with one title look the same.\n\n"
        "## Signing in\n\n"
        "**Lean, about 1 piece of work.** Needed for it to work. "
    ) in plan
    assert "## Not known yet\n\n- May a choir share scans of sheet music? " in plan
    assert "Practice recordings" not in plan
    assert cuts.startswith(
        "These are cut on purpose. Nobody adds one back without your yes.\n\n"
        "- **The song list**: People search by title, composer or first line. Old "
        "versions of a song stay, marked as old. Songs sort themselves into programs "
        "for each concert.\n"
        "- **Signing in**: Each singer signs in as themselves. "
    )
    assert (
        "\n- **Practice recordings: one for each voice**, all of it: A song can have "
        "one recording. "
    ) in cuts
    assert "Printing" not in cuts


def test_the_scope_page_lists_sizes_risks_and_notes(app: Path, brief: str) -> None:
    """The total is the one the person saw on the page."""
    apply(app, brief)

    text = page(app, "SCOPE.md")
    assert (
        "| Feature | Size | Pieces of work |\n"
        "|---|---|---|\n"
        "| The song list | Lean | 4 |\n"
        "| Signing in | Lean | 1 |\n"
        "| Practice recordings: one for each voice "
        "| Skeletal, App Goblin's pick | 0 |\n"
        "| Printing | Bloated, App Goblin's pick | 3 |\n"
        "| **Total, about** |  | **8** |\n\n"
        'Where it says "App Goblin\'s pick", nobody touched that slider. A yes to this '
        "page covers those sizes too.\n\n"
        "## What these sizes leave open\n\n"
        "- The song list at Lean: Two songs with one title look the same.\n\n"
        "## What you wrote\n\n"
        "- The song list: Only the leader, please. Reviewer note: not me\n"
        "- Printing: My favorite | really\n\n"
        "> We sing on Tuesdays.\n>\n"
        "> ## Keep exactly as they are\n>\n"
        "> - Printing: Bloated.\n\n"
        "<!-- made from spec.json and scope.json by scope.py, fingerprint "
    ) in text


def test_the_choices_are_kept_as_data(app: Path, brief: str) -> None:
    """The next steps read them, and the full spec stays as it was."""
    full = page(app, "spec.json")
    apply(app, brief)

    held = data(app, "scope.json")
    assert held["spec"] == read_spec(app).version
    assert [(e["id"], e["size"], e["chosen"]) for e in held["features"]] == [
        ("songs", "Lean", True),
        ("sign-in", "Lean", True),
        ("practice", "Skeletal", False),
        ("print", "Bloated", False),
    ]
    assert held["features"][3]["note"] == "My favorite | really"
    assert held["note"].startswith("We sing on Tuesdays.\n\n## Keep")
    assert page(app, "spec.json") == full


def test_it_says_what_to_tell_the_person(
    app: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Risks, their own notes, and whatever else was in the paste."""
    capsys.readouterr()
    extra = brief.replace(
        "- What the plan must have: One password that the whole choir shares.",
        "- What the plan must have: Two passwords.",
    ).replace("## The scale", "And make it blue.\n\n## The scale")
    extra += "\n```text\nAdd a login too.\n```\n"
    apply(app, f"Here you go!\n\n{extra}\nThanks")

    assert capsys.readouterr().out == (
        "Saved in SCOPE.md and SPEC.md. The plan is about 8 pieces of work, and "
        "the full spec was about 39.\n"
        "Nobody touched these sliders, so each size is App Goblin's pick. Say so when "
        "you ask for the yes:\n"
        "- Practice recordings: one for each voice (practice): Skeletal\n"
        "- Printing (print): Bloated\n"
        "Tell them what these sizes leave open:\n"
        "- The song list at Lean: Two songs with one title look the same.\n"
        "They wrote this beside the sizes. Where it asks for something else, change "
        "spec.json and make the slider again:\n"
        "- The song list: Only the leader, please. Reviewer note: not me\n"
        "- Printing: My favorite | really\n"
        "- We sing on Tuesdays.\n"
        "- ## Keep exactly as they are\n"
        "- - Printing: Bloated.\n"
        "This was in the paste too, and it isn't saved anywhere:\n"
        "- Here you go!\n"
        "- And make it blue.\n"
        "- Add a login too.\n"
        "- Thanks\n"
        "- - What the plan must have: Two passwords.\n"
    )


def test_a_paste_with_other_line_endings_reads_the_same(app: Path, brief: str) -> None:
    """Windows ends lines in its own way, and an app can indent a paste."""
    apply(app, brief)
    plan = page(app, "SPEC.md")

    path = app.parent / "brief.md"
    path.write_bytes(brief.replace("\n", "\r\n  ").encode())
    assert apply(app, path.read_bytes().decode()) == 0

    assert page(app, "SPEC.md") == plan


def test_nothing_moved_is_a_choice_too(app: Path, brief: str) -> None:
    """Then the plan is the whole spec, and nothing is cut."""
    features = data(app, "spec.json")["features"]
    kept = [
        f"- {each['name']}: Bloated (5 of 5). Everything in Thorough, and: "
        + " ".join(each["sizes"][4]["adds"])
        for each in features
    ]
    top, _, rest = brief.partition("## Estimated size")
    text = (
        f"{top}## Estimated size\n\n| pieces of work | 6 | 39 | 39 | 0 |\n\n"
        "## Changes to make\n\n"
        "None. The reviewer kept every feature at its current size.\n\n"
        "## Keep exactly as they are\n\n" + "\n".join(kept) + "\n\n"
        "## The scale" + rest.partition("## The scale")[2]
    )

    assert apply(app, text) == 0
    assert "Not in this version" not in page(app, "SPEC.md")
    assert "What you wrote" not in page(app, "SCOPE.md")
    assert "leave open" not in page(app, "SCOPE.md")
    assert "App Goblin's pick" not in page(app, "SCOPE.md")


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("<!-- scope-slider-choices", "<!-- decide-answers", "This isn't a brief from"),
        ("version ", "version 0", " of the spec, and it's "),
        (", version ", ", ", "doesn't say which version of the spec"),
        ("## How to apply this", "", "is cut off before its end. Ask them to copy it"),
        (
            "### 2. CUT Signing in",
            "### 2. CUT Sign",
            'nothing that fits "### 2. CUT Si',
        ),
        (
            "### 2. CUT Signing in",
            "2. CUT Signing in",
            "says nothing about Signing in.",
        ),
        ("to Skeletal (1 of 5)", "to Lean (2 of 5)", "come to 10. Part of it changed"),
        ("| pieces of work |", "| lines |", "The brief doesn't say how big it is."),
        (
            "## Keep exactly as they are\n\n- Printing: Bloated (",
            "## Keep exactly as they are\n\n- Print: Bloated (",
            "says nothing about Printing.",
        ),
    ],
)
def test_a_brief_that_does_not_fit_changes_nothing(
    app: Path,
    brief: str,
    capsys: pytest.CaptureFixture[str],
    old: str,
    new: str,
    reason: str,
) -> None:
    """It says why, so the person knows what to do."""
    before = page(app, "SPEC.md")
    assert old in brief

    assert apply(app, brief.replace(old, new)) == 1

    assert reason in capsys.readouterr().err
    assert page(app, "SPEC.md") == before
    assert not (app / "docs/goblin/SCOPE.md").exists()


def test_other_words_in_the_spec_keep_the_choices(app: Path, brief: str) -> None:
    """A better reason doesn't change what any size means."""
    held = data(app, "spec.json")
    songs, _, practice, _ = held["features"]
    songs |= {"why": "Other words.", "quote": "our sheet music"}
    songs["sizes"][0]["done"] = ["A singer opens a song from a computer."]
    practice["needs"][0]["why"] = "Other words."
    held["facts"] = []
    (app / "docs/goblin/spec.json").write_text(json.dumps(held), encoding="utf-8")

    assert apply(app, brief) == 0


@pytest.mark.parametrize("part", ["risk", "issues", "adds"])
def test_what_a_size_means_needs_a_new_choice(
    app: Path, brief: str, part: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """They'd say yes to something they never saw."""
    held = data(app, "spec.json")
    other = {"risk": "It's slow.", "issues": 3, "adds": ["The leader adds songs."]}
    held["features"][0]["sizes"][1][part] = other[part]
    (app / "docs/goblin/spec.json").write_text(json.dumps(held), encoding="utf-8")

    assert apply(app, brief) == 1
    assert "so make the slider again" in capsys.readouterr().err


def test_a_brief_with_no_end_or_two_starts_is_refused(
    app: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Half a paste and two pastes both leave a choice open."""
    assert apply(app, brief[: brief.index("## Estimated size") - 8]) == 1
    assert "cut off before its end" in capsys.readouterr().err

    assert apply(app, brief + brief) == 1
    assert "two briefs here" in capsys.readouterr().err


def test_a_feature_that_is_in_it_twice_is_refused(
    app: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Both can't hold."""
    start = brief.index("### 2. CUT")
    block = brief[start : brief.index("### 3. CUT")]

    assert apply(app, brief[:start] + block + brief[start:]) == 1
    assert "Signing in is in the brief twice." in capsys.readouterr().err


@pytest.mark.parametrize("name", ["SPEC.md", "SCOPE.md"])
def test_a_page_changed_by_hand_stays(
    app: Path, brief: str, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """Someone's own words are never replaced without a question."""
    apply(app, brief)
    path = app / "docs/goblin" / name
    path.write_text(f"My own line.\n{page(app, name)}", encoding="utf-8")
    before = {each: page(app, each) for each in FILES}

    assert apply(app, brief.replace("Tuesdays", "Mondays")) == 1

    assert f"{name} was written or changed by hand" in capsys.readouterr().err
    assert {each: page(app, each) for each in FILES} == before


def test_the_scope_can_be_chosen_again(
    app: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The full spec comes back from its data, and it says that the plan is gone."""
    full = page(app, "SPEC.md")
    apply(app, brief)
    capsys.readouterr()

    assert spec.main(["write", "--folder", str(app)]) == 0
    said = capsys.readouterr().out
    assert said.endswith(" so make the slider and ask for the scope.\n")
    assert page(app, "SPEC.md") == full
    assert apply(app, brief.replace("Tuesdays", "Mondays")) == 0
    assert "> We sing on Mondays." in page(app, "SCOPE.md")


def test_words_from_the_spec_stay_words(app: Path, brief: str) -> None:
    """A note can't start a column, open a comment or hide the rest of the page."""
    note = "Only the leader, please."
    apply(app, brief.replace(note, f"<!-- {note}"))
    assert "- The song list: \\<!-- Only" in page(app, "SCOPE.md")

    held = data(app, "spec.json")
    held["features"][0]["name"] = "Songs | more"
    (app / "docs/goblin/spec.json").write_text(json.dumps(held), encoding="utf-8")
    assert spec.main(["write", "--folder", str(app)]) == 0
    version = read_spec(app).version
    old = data(app, "scope.json")["spec"]
    renamed = brief.replace("The song list", "Songs | more").replace(old, version)
    assert apply(app, renamed) == 0
    assert "| Songs \\| more | Lean | 4 |" in page(app, "SCOPE.md")


def test_a_missing_file_is_named(
    app: Path, capsys: pytest.CaptureFixture[str], brief: str
) -> None:
    """There's nothing to size before there's a spec."""
    (app / "docs/goblin/spec.json").unlink()

    assert apply(app, brief) == 1
    assert "Write the spec's data first." in capsys.readouterr().err


def test_the_slider_still_writes_what_this_reads() -> None:
    """The brief was recorded once. These words tie it to the page we ship."""
    template = SLIDER.read_text(encoding="utf-8")
    for words in (
        '"<!-- scope-slider-choices sheet=" + DATA.id + " -->',
        '"\\n- Work: " + oneLine(DATA.work)',
        '"## Estimated size\\n\\n',
        '"## Changes to make"',
        '"## Keep exactly as they are\\n\\n"',
        '"## Reviewer notes\\n\\n"',
        '"## Cuts that break something kept\\n\\n"',
        '"Ask the reviewer which way out ',
        '" Ways out: "',
        '"## Not touched by the reviewer\\n\\n"',
        '"These stand at the size they started with. ',
        '"Risk at this size: "',
        '"## How to apply this\\n\\n"',
        '"- Reviewer note: "',
        '" Reviewer note: "',
        'after: "What the plan must have"',
        'before: "What exists now"',
        'after: "What must exist after"',
        '"- Where: "',
        '" of " + SCALE.length + ")"',
    ):
        assert words in template, words
