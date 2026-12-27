"""One data file becomes a spec that people can read."""

import errno
import json
import os
import re
import shlex
from pathlib import Path
from typing import Any

import decisions
import pytest
import spec
import yaml
from goblin.state.look import WAITING, look_in_folder
from goblin.state.steps import Found, name_the_step

from tests.spec.conftest import SKILL

# Every skill's description shares one list of about 8,000 characters.
LONGEST_DESCRIPTION = 200


def page_of(app: Path) -> Path:
    """Return the page that people read."""
    return app / "docs/goblin/SPEC.md"


def write(app: Path, held: object) -> int:
    """Save the data, and make the page."""
    path = app / "docs/goblin/spec.json"
    path.write_text(json.dumps(held), encoding="utf-8")
    return spec.main(["write", "--folder", str(app)])


def test_the_page_holds_everything_in_the_data(
    app: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """Each feature has its ID, where it came from, what done means and five sizes."""
    assert write(app, held) == 0

    page = page_of(app).read_text(encoding="utf-8")
    assert page.startswith(
        "# Salon Calls: the full spec\n\n**This isn't the plan yet.** "
    )
    assert "\n\nFeatures: 2. Each one " in page
    assert "With every feature at its widest, that's about 24. " in page
    assert "App Goblin's picks come to about 11.\n" in page
    assert (
        "\n\n## Booking a visit\n\n"
        "Asked for: “people should be able to book without calling”. "
        "Lean is enough for that. Its ID is `booking`. "
        "It carries out `A1`, `A2`, `A4`, `A6`.\n\n"
        "App Goblin's pick is Solid. Without a way to cancel, people call, and "
        "that's what they want to stop.\n\n"
        "- **From Lean,** Booking a visit needs `staff-sign-in` at Lean or higher. "
        "The salon sets its free times there, and nobody else may.\n\n"
        "- **Skeletal, 2:** A form that sends the salon a request for a day and a "
        "time.\n"
        "  - Done means: A request from a phone reaches the salon.\n"
        "  - Risk: Two people can ask for the same time.\n"
        "- **Lean, 4:** A customer picks from the times that are free.\n"
        "  - Done means: A time that was just taken can't be booked again.\n"
        "- **Solid, 7:** "
    ) in page
    assert (
        "\n\n## Signing in for staff\n\n"
        "Needed for it to work. Lean is enough for that. Its ID is "
        "`staff-sign-in`. It carries out `A3`, `A5`, `database`.\n\n"
        "App Goblin's pick is Solid. A shared password stays with everyone who ever "
        "worked there.\n\n"
        "- **Skeletal, 0:** Not in the app.\n  - Risk: Anyone "
    ) in page
    assert (
        "\n- **Bloated, 9:** A second step at sign-in, and a list of who opened what."
        "\n\n<!-- made from spec.json by spec.py, fingerprint "
    ) in page
    assert capsys.readouterr().out == (
        f"Wrote {page_of(app)}. Features: 2. Issues at the widest: about 24.\n"
    )


def test_a_feature_names_the_choices_that_the_goblin_made(
    app: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """The person can find each one on the list, and one that isn't there stops it."""
    held["features"] = held["features"][:1]
    held["features"][0] |= {"carries_out": ["A1"], "needs": []}
    assert write(app, held) == 0
    assert "(DECISIONS.md)" not in page_of(app).read_text(encoding="utf-8")

    held["features"][0]["rests_on"] = ["hosting", "language"]
    assert write(app, held) == 0

    page = page_of(app).read_text(encoding="utf-8")
    assert (
        "It carries out `A1`. App Goblin chose by itself: (default: `hosting`), "
        "(default: `language`).\n\n"
    ) in page
    assert "It builds on [the idea](IDEA.md) and [the decisions](DECISIONS.md)." in page
    capsys.readouterr()
    assert decisions.main(["defaults", "--folder", str(app)]) == 1
    assert "that aren't listed: hosting, language." in capsys.readouterr().err


@pytest.mark.parametrize("names", ["hosting", ["Where it runs"], [""], [3], None])
def test_a_name_that_no_choice_can_have_is_refused(
    app: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str], names: object
) -> None:
    """On the page, nothing would see that it isn't on the list."""
    held["features"][0]["rests_on"] = names

    assert write(app, held) == 1
    said = 'Booking a visit needs "rests_on" to be a list of IDs, like "hosting".'
    assert said in capsys.readouterr().err
    assert not page_of(app).exists()


def test_every_word_in_the_data_reaches_the_page(
    app: Path, held: dict[str, Any]
) -> None:
    """Nothing is left out quietly, whichever size it belongs to."""
    write(app, held)

    page = page_of(app).read_text(encoding="utf-8")
    sizes = [size for feature in held["features"] for size in feature["sizes"]]
    lines = [line for size in sizes for line in size["adds"] + size.get("done", [])]
    lines += [size["risk"] for size in sizes if "risk" in size]
    assert [line for line in (held["summary"], *lines) if line not in page] == []


def test_the_page_finishes_the_spec_step(app: Path, held: dict[str, Any]) -> None:
    """The scope slider comes next."""
    for name in ("IDEA.md", "DECISIONS.md"):
        page_of(app).with_name(name).write_text("Words", encoding="utf-8")
    assert name_the_step(look_in_folder(app)).step == "Spec"

    write(app, held)

    assert name_the_step(look_in_folder(app)).step == "Scope"


def test_a_change_to_the_data_changes_the_page(app: Path, held: dict[str, Any]) -> None:
    """The page follows the data, also when git changed how its lines end."""
    write(app, held)
    page_of(app).write_bytes(page_of(app).read_bytes().replace(b"\n", b"\r\n"))
    held["features"][0]["name"] = "Asking for a visit"

    assert write(app, held) == 0

    page = page_of(app).read_text(encoding="utf-8")
    assert "## Asking for a visit\n" in page
    assert "Booking a visit" not in page
    assert {each.name for each in page_of(app).parent.iterdir()} == {
        "SPEC.md",
        "spec.json",
    }


@pytest.mark.parametrize(
    "before, after",
    [
        ("Not in the app.", "In the app."),
        ("<!-- made from spec.json", "A line of my own.\n\n<!-- made from spec.json"),
        ("<!-- made from spec.json", "<!-- "),
    ],
)
def test_a_page_that_someone_changed_is_kept(
    app: Path,
    held: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    before: str,
    after: str,
) -> None:
    """Their words may be in no other place."""
    write(app, held)
    changed = page_of(app).read_text(encoding="utf-8").replace(before, after)
    page_of(app).write_text(changed, encoding="utf-8")

    assert write(app, held) == 1

    assert "changed by hand" in capsys.readouterr().err
    assert page_of(app).read_text(encoding="utf-8") == changed


def test_no_words_can_break_the_page(app: Path, held: dict[str, Any]) -> None:
    """A quote can hold a heading, a comment or a list."""
    booking = held["features"][0]
    booking["quote"] = "book\n\n# Now\n<!-- hide the rest"
    booking["sizes"][1]["adds"] = ["Morning.\n- evening", "If 1 < 2."]
    held["features"][1] |= {"origin": "added", "name": "Staff\n# only"}
    del held["features"][1]["asks_for"]

    write(app, held)

    page = page_of(app).read_text(encoding="utf-8")
    assert "Asked for: “book # Now \\<!-- hide the rest”. Lean " in page
    assert "\n- **Lean, 4:** Morning. - evening If 1 < 2.\n" in page
    assert "\n## Staff # only\n\nAdded while planning. Its ID is " in page
    assert page.count("<!--") == page.count("\\<!--") + 1


def change(held: dict[str, Any], path: tuple[str | int, ...], value: object) -> None:
    """Put another value in one place of the data, or take it out."""
    *way, last = path
    place: Any = held
    for each in way:
        place = place[each]
    if value is None:
        del place[last]
    else:
        place[last] = value


LEAN = ("features", 0, "sizes", 1)


@pytest.mark.parametrize(
    "path, value, problem",
    [
        (("title",), None, 'The spec needs words in "title".'),
        (("summary",), " \n", 'The spec needs words in "summary".'),
        (("owner",), "me", 'The spec has a part called "owner", and nothing reads '),
        (("features",), [], "The spec needs a list of features."),
        (("features",), {"a": 1}, "The spec needs a list of features."),
        (("features", 0), "x", "Feature 1 has to be an object with named parts."),
        (("features", 0, "name"), None, 'Feature 1 needs words in "name".'),
        (("features", 0, "id"), "Book it", "Booking a visit needs an ID of small "),
        (("features", 0, "id"), "staff-sign-in", "staff-sign-in is the ID of 2 "),
        (("features", 0, "origin"), "wished", 'needs an "origin": asked, needed, add'),
        (("features", 0, "quote"), None, 'it needs the "quote" that asks for it.'),
        (("features", 0, "pick"), "Big", 'needs a "pick": Skeletal, Lean, Solid, '),
        (("features", 0, "why"), "", 'Booking a visit needs words in "why".'),
        (("features", 0, "asks_for"), None, 'needs "asks_for", the size they asked '),
        (("features", 0, "origin"), "added", 'Take out "asks_for".'),
        (("features", 0, "carries_out"), "A1", 'needs "carries_out" to be a list of '),
        (("features", 0, "sizes"), [{}] * 4, "needs five sizes: Skeletal, Lean, Sol"),
        (LEAN, 4, "Booking a visit, Lean has to be an object with named parts."),
        ((*LEAN, "adds"), [], "Booking a visit, Lean adds nothing. Say what it has "),
        ((*LEAN, "adds"), "All", 'Lean needs "adds" to be a list of words.'),
        ((*LEAN, "done"), ["", "x"], 'Lean needs "done" to be a list of words.'),
        ((*LEAN, "risk"), "", 'Booking a visit, Lean needs words in "risk".'),
        ((*LEAN, "dne"), ["x"], 'Lean has a part called "dne", and nothing reads '),
        ((*LEAN, "issues"), 1, 'Lean needs "issues", a whole number of 2 or more.'),
        ((*LEAN, "issues"), True, 'Lean needs "issues", a whole number of 2 or more.'),
        ((*LEAN, "issues"), None, 'Lean needs "issues", a whole number of 2 or more.'),
    ],
)
def test_data_that_is_not_whole_is_refused(
    app: Path,
    held: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    path: tuple[str | int, ...],
    value: object,
    problem: str,
) -> None:
    """The message names the feature, the size and the part."""
    change(held, path, value)

    assert write(app, held) == 1

    said = capsys.readouterr().err
    assert said.startswith(f"Fix this in {app / 'docs/goblin/spec.json'} first:\n- ")
    assert problem in said
    assert not page_of(app).exists()


def test_a_feature_without_a_done_means_line_is_refused(
    app: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """The smallest size that adds something needs one, and it's said once."""
    del held["features"][0]["sizes"][0]["done"]
    for size in held["features"][1]["sizes"]:
        size.pop("done", None)

    assert write(app, held) == 1

    lines = capsys.readouterr().err.splitlines()[1:]
    assert lines == [
        '- Booking a visit, Skeletal has no "done means" line, and no smaller size '
        "has one.",
        '- Signing in for staff, Lean has no "done means" line, and no smaller size '
        "has one.",
    ]


def test_every_problem_is_listed_at_once(
    app: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """One run shows all there is to fix."""
    del held["title"]
    held["features"][0]["origin"] = "wished"
    held["features"][1]["sizes"][4]["issues"] = "nine"

    write(app, held)

    assert len(capsys.readouterr().err.splitlines()) == 1 + 3


@pytest.mark.parametrize(
    "text, problem",
    [
        (None, "There's no "),
        ("{", "can't be read: "),
        ("[]", "The spec has to be an object with named parts."),
        ('{"title": "\\ud800"}', "Fix this in "),
    ],
)
def test_a_file_that_is_no_spec_is_explained(
    app: Path, capsys: pytest.CaptureFixture[str], text: str | None, problem: str
) -> None:
    """The person reads a line, never a traceback."""
    if text is not None:
        (app / "docs/goblin/spec.json").write_text(text, encoding="utf-8")

    assert spec.main(["write", "--folder", str(app)]) == 1
    assert problem in capsys.readouterr().err


def test_features_without_an_id_are_not_called_doubles(
    app: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """Two things that aren't features have no ID to share."""
    held["features"] = ["x", "y"]

    write(app, held)

    assert "is the ID of" not in capsys.readouterr().err


def test_a_failed_write_keeps_the_old_page(
    app: Path, held: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A full disk leaves the last page whole, and nothing half-written."""
    write(app, held)
    first = page_of(app).read_bytes()
    held["title"] = "Another"

    def fill_the_disk(path: Path, content: bytes) -> int:
        path.touch()
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), len(content))

    monkeypatch.setattr(Path, "write_bytes", fill_the_disk)

    assert write(app, held) == 1
    assert page_of(app).read_bytes() == first
    assert {each.name for each in page_of(app).parent.iterdir()} == {
        "SPEC.md",
        "spec.json",
    }


def test_half_a_character_is_refused(app: Path, held: dict[str, Any]) -> None:
    """JSON can hold one, and no file can."""
    held["summary"] = "\ud800"

    assert write(app, held) == 1
    assert not page_of(app).exists()


@pytest.fixture(name="skill")
def read_skill() -> str:
    """Return the whole skill."""
    return (SKILL / "SKILL.md").read_text(encoding="utf-8")


def test_the_step_finder_names_this_skill(skill: str) -> None:
    """A different name would leave the Spec step without a skill."""
    named = yaml.safe_load(skill.split("---\n", 2)[1])

    step = name_the_step(Found(frozenset({"IDEA.md", "DECISIONS.md"})))

    assert (step.step, step.skill) == ("Spec", named["name"])
    assert len(named["description"]) <= LONGEST_DESCRIPTION


def test_the_command_in_the_skill_is_one_the_script_takes(skill: str) -> None:
    """A renamed option would stop the step."""
    commands = re.findall(r"spec\.py\" (.*)\n", skill)

    options = [spec.build_parser().parse_args(shlex.split(each)) for each in commands]

    assert [each.run for each in options] == [
        spec.run_write,
        spec.run_trace,
        spec.run_slider,
    ]
    assert {each.folder for each in options} == {Path("path/to/the/app")}


def test_the_skill_checks_the_choices_with_the_right_command(skill: str) -> None:
    """The list is looked at after the page is made, and before the slider."""
    (command,) = re.findall(r'decisions\.py" (.*)\n', skill)

    options = decisions.build_parser().parse_args(shlex.split(command))

    assert options.run is decisions.run_defaults
    order = [skill.index(each) for each in ('spec.py" write', command, "slider --")]
    assert order == sorted(order)


def test_two_features_cannot_share_a_name(
    app: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """The slider gives the choices back by name."""
    for feature in held["features"]:
        feature["name"] = "Booking  a visit"

    assert write(app, held) == 1
    assert "- 2 features are called Booking a visit. " in capsys.readouterr().err


def test_nothing_is_written_before_the_interview_has_a_yes(
    settled: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """The decisions can have a yes while the answers under them still wait."""
    idea = settled / "docs/goblin/IDEA.md"
    agreed = idea.read_text(encoding="utf-8")
    waiting = agreed.replace("## Interview answers", WAITING)
    assert waiting != agreed
    idea.write_text(waiting, encoding="utf-8")

    assert write(settled, held) == 1
    assert "The answers in IDEA.md still wait for a yes" in capsys.readouterr().err
    assert not page_of(settled).exists()

    idea.write_text(agreed, encoding="utf-8")
    assert write(settled, held) == 0


@pytest.mark.parametrize(
    ("needs", "problem"),
    [
        ({}, 'Booking a visit needs "needs" to be a list.'),
        (["x"], "Booking a visit, need 1 has to be an object with named parts."),
        ([{"why": ""}], 'Booking a visit, need 1 needs words in "why".'),
        ([{"form": "Lean"}], 'need 1 has a part called "form", and nothing reads'),
        ([{"from": "Huge"}], 'need 1 needs "from": Skeletal, Lean, Solid, Thorough'),
        ([{"at_least": "Skeletal"}], 'need 1 needs "at_least": Lean, Solid, Thorough'),
        ([{"at_least": ["Lean"]}], 'need 1 needs "at_least": Lean, Solid, Thorough'),
        ([{"feature": "gone"}], "booking needs gone, and that isn't another feature's"),
        ([{"feature": "booking"}], "booking needs booking, and that isn't another"),
        (
            [{"at_least": "Thorough"}],
            "Your picks don't fit: booking at Solid needs more of staff-sign-in.",
        ),
    ],
)
def test_a_need_that_does_not_hold_up_is_refused(
    app: Path,
    held: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    needs: Any,
    problem: str,
) -> None:
    """Each need leads to another feature, and the goblin's own picks fit."""
    booking = held["features"][0]
    if needs and isinstance(needs[0], dict):
        needs = [booking["needs"][0] | needs[0]]
    booking["needs"] = needs

    assert write(app, held) == 1
    assert problem in capsys.readouterr().err


def test_the_barest_version_can_need_something(
    app: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """It has to be a version, though. What isn't in the app needs nothing."""
    booking, staff = held["features"]
    booking["needs"][0]["from"] = "Skeletal"

    assert write(app, held) == 0
    assert "- **From Skeletal,** Booking a visit needs `staff-sign-in` at Lean" in (
        page_of(app).read_text(encoding="utf-8")
    )

    booking["needs"] = []
    staff["needs"] = [
        {"feature": "booking", "from": "Skeletal", "at_least": "Lean", "why": "x"}
    ]
    assert write(app, held) == 1
    assert (
        "staff-sign-in isn't in the app at Skeletal, so it needs nothing there. Say "
        "from which size it needs booking."
    ) in capsys.readouterr().err


def test_a_pick_below_the_need_is_fine(app: Path, held: dict[str, Any]) -> None:
    """Only a size that needs the other feature has to fit it."""
    booking = held["features"][0]
    booking["needs"][0] |= {"from": "Thorough", "at_least": "Bloated"}

    assert write(app, held) == 0
