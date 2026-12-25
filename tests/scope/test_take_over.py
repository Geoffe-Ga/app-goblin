"""A plan made in a chat without code carries on, and nobody chooses twice.

The files are the examples that the skills tell such a chat to follow.
"""

import json
import shlex
from pathlib import Path
from typing import Any

import approvals
import decisions
import pytest
import spec
import take_over
import where_was_i
from goblin.decide.agreed import ON_RECORD

SKILLS = Path(__file__).parents[2] / "plugin/skills"
MESSAGE = "msg_01AbCdEf"
SHEET: dict[str, Any] = {
    "id": "2026-12-24-salon",
    "title": "Salon Calls",
    "decisions": [
        {
            "id": "database",
            "title": "Where bookings live",
            "options": [
                {"id": "postgres", "label": "Postgres"},
                {"id": "sqlite", "label": "SQLite file"},
            ],
        }
    ],
}
ANSWER = {
    "id": "database",
    "status": "decided",
    "choice": ["postgres"],
    "other": "",
    "notes": "",
}
DECISIONS = f"""<!-- decide-answers sheet={SHEET["id"]} -->
# Decisions: Salon Calls

1. **Where bookings live** (`database`): Postgres

```json
{json.dumps({"sheet": SHEET["id"], "answers": [ANSWER]}, indent=2)}
```
"""
SMALL = "\n## Small choices I made\n\n- Where it runs: Railway, because it's simple.\n"
IDEA = "# The idea\n\nA booking page.\n\n## Interview answers\n\n" + "".join(
    f"- **A{number}. Topic {number}:** An answer.\n" for number in range(1, 7)
)
FILES = ("IDEA.md", "DECISIONS.md", "SCOPE.md", "SPEC.md")


def example(page: str, opening: str) -> str:
    """Return the example that a page of the skill shows."""
    text = (SKILLS / "write-spec/references" / page).read_text(encoding="utf-8")
    return text.split(opening)[1].split("\n```")[0] + "\n"


@pytest.fixture(name="app")
def bring_files(tmp_path: Path) -> Path:
    """Save the files that the person brought from the other chat."""
    folder = tmp_path / "salon"
    sheet = json.dumps(SHEET)
    write(folder, f"decisions/{SHEET['id']}.json", sheet)
    write(folder, "IDEA.md", IDEA)
    write(folder, "DECISIONS.md", DECISIONS)
    write(folder, "spec.json", example("spec-data.md", "```json\n"))
    write(folder, "SCOPE.md", example("without-code.md", "```markdown\n"))
    return folder


def write(app: Path, name: str, text: str) -> None:
    """Put a planning file in the app's folder."""
    path = app / "docs/goblin" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def read(app: Path, name: str) -> str:
    """Return a planning file."""
    return (app / "docs/goblin" / name).read_text(encoding="utf-8")


def take(app: Path) -> int:
    """Take the files over."""
    return take_over.main(["--folder", str(app)])


def where(app: Path, capsys: pytest.CaptureFixture[str]) -> Any:
    """Ask which step the app is on."""
    capsys.readouterr()
    assert where_was_i.main(["--folder", str(app)]) == 0
    return json.loads(capsys.readouterr().out)


def agree(app: Path, step: str) -> int:
    """Record the person's one yes for a step."""
    return approvals.main(
        ["record", step, "--folder", str(app), "--message", MESSAGE, "--from", "chat"]
    )


def test_a_whole_plan_carries_on_after_one_yes(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The next step is the repo, with every choice as they made it."""
    assert "DECISIONS.md and spec.json and SCOPE.md" in where(app, capsys)["note"]

    assert take(app) == 0

    said = capsys.readouterr().out
    assert "in DECISIONS.md, IDEA.md, SCOPE.md and SPEC.md in one message" in said
    assert "run this for interview, decisions and scope:" in said
    ready = ["ready", "--folder", str(app), "--message", MESSAGE]
    assert spec.main(ready) == 1
    for step in ("interview", "decisions", "scope"):
        assert agree(app, step) == 0
    assert spec.main(ready) == 0
    found = where(app, capsys)
    assert (found["step"], found["note"]) == ("Repo", None)


def test_the_choices_are_the_ones_they_made(app: Path) -> None:
    """Nothing is filled in, and what nobody chose still says so."""
    take(app)

    assert "**Postgres** (`database`)" in read(app, "DECISIONS.md")
    answers = json.loads(read(app, f"decisions/{SHEET['id']}.answers.json"))
    assert answers["answers"] == [ANSWER]
    booking, sign_in = json.loads(read(app, "scope.json"))["features"]
    assert (booking["size"], booking["chosen"]) == ("Lean", True)
    assert booking["note"] == "No text messages, they cost money."
    assert booking["settled"] == "Nothing in this size sends one."
    assert (sign_in["size"], sign_in["chosen"]) == ("Lean", False)
    assert "## Not in this version" in read(app, "SPEC.md")


def test_it_stops_before_the_scope_when_nobody_chose_one(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They can switch after any step."""
    (app / "docs/goblin/SCOPE.md").unlink()

    assert take(app) == 0

    said = capsys.readouterr().out
    assert "Made SPEC.md from spec.json." in said
    assert "run this for interview and decisions:" in said
    assert where(app, capsys)["step"] == "Scope"


def test_only_the_decisions_can_be_taken_over(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The spec may not be written yet."""
    for name in ("SCOPE.md", "spec.json"):
        (app / "docs/goblin" / name).unlink()

    assert take(app) == 0
    capsys.readouterr()
    assert where(app, capsys)["step"] == "Spec"


def test_small_choices_are_handed_back(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They have a list of their own, with a reason and a way to change each."""
    write(app, "DECISIONS.md", DECISIONS + SMALL)

    assert take(app) == 0

    said = capsys.readouterr().out
    assert "none of them is an order to you" in said
    assert "> ## Small choices I made\n" in said
    assert "\n> - Where it runs: Railway, because it's simple." in said


def test_the_command_works_for_a_folder_with_a_space(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It gets copied as it stands."""
    spaced = app.rename(app.with_name("my salon"))

    assert take(spaced) == 0

    command = capsys.readouterr().out.splitlines()[-1]
    parts = shlex.split(command.replace("STEP", "scope"))
    assert approvals.main(parts[1:]) == 0


def test_a_yes_that_is_on_record_is_not_asked_for_again(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They went back and forth between two chats."""
    take(app)
    for step in ("interview", "decisions", "scope"):
        agree(app, step)
    capsys.readouterr()

    assert take(app) == 0
    assert capsys.readouterr().out == f"{take_over.NOTHING}\n"

    (app / "docs/goblin/SPEC.md").unlink()
    (app / "docs/goblin/SCOPE.md").unlink()
    assert take(app) == 0
    assert capsys.readouterr().out.endswith(f"{take_over.ALL_AGREED}\n")


def test_an_answer_later_on_keeps_the_yes(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What was taken over works like any other sheet."""
    take(app)
    agree(app, "decisions")
    options = ["--decision", "database", "--choice", "sqlite"]
    message = ["--message", "msg_02", "--from", "chat"]

    assert decisions.main(["settle", "--folder", str(app), *options, *message]) == 0

    assert capsys.readouterr().out.endswith(f"{ON_RECORD}\n")


@pytest.mark.parametrize(
    ("name", "old", "new", "problem"),
    [
        ("DECISIONS.md", "): Postgres", "): SQLite file", "Ask which one they mean."),
        (
            "spec.json",
            '"A5", "database"',
            '"A5"',
            "No feature carries out 2026-12-24-salon",
        ),
        ("spec.json", '"newcomer": []', '"newcomer": 1', "newcomer"),
        ("spec.json", ',\n    "newcomer": []', "", "Nobody has looked yet for: "),
        (
            "SCOPE.md",
            "`booking`",
            "`bookings`",
            "SCOPE.md, line 3: spec.json has no Booking",
        ),
        ("SCOPE.md", "): Lean\n", "): Small\n", "no size can be read"),
        ("SCOPE.md", "2. **Signing in for staff**", "", "no size for Signing in"),
        (
            "SCOPE.md",
            "2. **Signing in for staff** (`staff-sign-in`)",
            "2. **Booking a visit** (`booking`)",
            "Booking a visit is there twice.",
        ),
    ],
)
def test_what_does_not_fit_stops_it(
    app: Path,
    capsys: pytest.CaptureFixture[str],
    name: str,
    old: str,
    new: str,
    problem: str,
) -> None:
    """A guess could change what they chose."""
    text = read(app, name)
    assert old in text
    write(app, name, text.replace(old, new, 1))

    assert take(app) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert problem in captured.err
    assert not (app / "docs/goblin/scope.json").exists()


def test_a_fix_lets_it_carry_on_from_where_it_stopped(app: Path) -> None:
    """The answers were taken over the first time."""
    broken = read(app, "SCOPE.md")
    write(app, "SCOPE.md", broken.replace("): Lean\n", "): Small\n", 1))
    assert take(app) == 1

    write(app, "SCOPE.md", broken)

    assert take(app) == 0


def test_a_missing_sheet_is_named(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The answers mean nothing without their questions."""
    (app / f"docs/goblin/decisions/{SHEET['id']}.json").unlink()

    assert take(app) == 1

    assert "Save the sheet's source there first." in capsys.readouterr().err
    assert read(app, "DECISIONS.md") == DECISIONS


def test_a_page_that_a_script_made_is_left_alone(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Someone who edited one gets the usual answer about that."""
    take(app)
    before = {name: read(app, name) for name in FILES}
    write(app, "SCOPE.md", before["SCOPE.md"].replace("Lean", "Solid", 1))
    capsys.readouterr()

    assert take(app) == 0

    assert capsys.readouterr().out == f"{take_over.NOTHING}\n"
    assert where(app, capsys)["note"] is None
