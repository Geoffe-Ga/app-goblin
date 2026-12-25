"""The repair skill proves the backup first, and its commands work."""

import json
import re
import shlex
from pathlib import Path

import approvals
import pytest
import rescue_backup
import rescue_repair
import yaml
from goblin.rescue.checks.plan import read_plan
from goblin.rescue.repair.ledger import OLD_KEY

from tests.rescue.sample import back_up, build_app, write_plan

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "rescue-repair" / "SKILL.md"
LONGEST_DESCRIPTION = 100


@pytest.fixture(name="text", scope="module")
def read_skill() -> str:
    """Return the whole skill."""
    return SKILL.read_text(encoding="utf-8")


@pytest.fixture(name="kiln")
def build_own_sample(tmp_path: Path) -> Path:
    """Return a sample app that a test can change."""
    folder = tmp_path / "kiln"
    folder.mkdir()
    return build_app(folder)


def run_record(app: Path, waiting: Path, backup: Path) -> int:
    """Write down what an app does."""
    plan = waiting / "plan.json"
    plan.write_text(write_plan(), encoding="utf-8")
    named = {"app": app, "plan": plan, "folder": waiting, "backup": backup}
    options = [
        word for name, path in named.items() for word in (f"--{name}", str(path))
    ]
    return rescue_repair.main(["record", *options])


def test_the_description_is_short(text: str) -> None:
    """Every skill's description shares one list."""
    named = yaml.safe_load(text.split("---\n", 2)[1])

    assert named["name"] == SKILL.parent.name
    assert len(named["description"]) < LONGEST_DESCRIPTION


def test_the_commands_in_the_skill_are_ones_the_script_takes(text: str) -> None:
    """A renamed option would stop the repair halfway."""
    commands = re.findall(r"rescue_repair\.py\" (.+)", text)
    parser = rescue_repair.build_parser()

    read = {
        shlex.split(command)[0]: parser.parse_args(
            shlex.split(command.replace("COMMIT", "ab" * 20))
        )
        for command in commands
    }

    assert {name: each.run for name, each in read.items()} == {
        "agree": rescue_repair.run_agree,
        "record": rescue_repair.run_record,
        "check": rescue_repair.run_check,
        "add-checks": rescue_repair.run_add_checks,
        "plant": rescue_repair.run_plant,
        "prove-checks": rescue_repair.run_prove_checks,
        "key": rescue_repair.run_key,
        "begin": rescue_repair.run_begin,
        "finish": rescue_repair.run_finish,
        "drop": rescue_repair.run_drop,
    }
    assert read["add-checks"].install == ["npm ci"]
    assert read["add-checks"].also == ["npm test"]
    assert (read["key"].done, read["key"].message) == ("retire", "ANSWER_ID")
    assert not read["record"].folder.is_relative_to(read["record"].app)


def test_the_yes_to_turning_a_key_off_is_kept_as_its_own(text: str) -> None:
    """The next command goes by it."""
    (command,) = re.findall(r"scripts/approvals\.py\" (.+)", text)

    kept = approvals.build_parser().parse_args(shlex.split(command))

    assert (kept.command, kept.step, kept.message) == ("record", OLD_KEY, "ANSWER_ID")


def test_the_plan_in_the_skill_can_be_read(text: str) -> None:
    """People copy the example."""
    (example,) = re.findall(r"```json\n(.*?)```", text, re.DOTALL)

    assert read_plan(example).tables.keys() == {"bookings", "members"}
    assert {*json.loads(example)} >= {"start", "visits"}


def test_the_holes_stay_out_of_the_app(
    kiln: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The app's repo can be public."""
    waiting = tmp_path / "waiting"
    backup = back_up(kiln, waiting)
    capsys.readouterr()

    assert run_record(kiln, waiting, backup) == 0

    said = capsys.readouterr().out
    assert "\n- a member: GET /api/bookings/2\n" in said
    assert "\nNot settled:\n- Nobody is written down as someone who may use" in said
    held = (waiting / "docs" / "goblin" / "holes.json").read_text(encoding="utf-8")
    holes = json.loads(held)
    assert len(holes) == 4
    assert holes[2] == {
        "who": "a member",
        "request": "GET /api/bookings/2",
        "what": "Anyone who signs in can get at someone else's record: GET "
        "/api/bookings/2.",
    }
    names = {path.name for path in (kiln / "tests").rglob("*") if path.is_file()}
    assert names == {"behavior.json", "check_behavior.py"}

    assert rescue_repair.main(["check", "--app", str(kiln)]) == 0
    assert capsys.readouterr().out == "The app does what it did before.\n"
    (kiln / "server" / "schema.sql").write_text("", encoding="utf-8")
    assert rescue_repair.main(["check", "--app", str(kiln)]) == 1
    error = capsys.readouterr().err
    assert error.startswith("The app does something else than before:\n- a stranger:")


@pytest.mark.parametrize("held", ["nothing", "half", "not complete"])
def test_nothing_is_written_before_the_backup_is_proved(
    kiln: Path, tmp_path: Path, held: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A repair that goes wrong would have no way back."""
    waiting = tmp_path / "waiting"
    backup = waiting / "kiln.zip"
    if held == "half":
        waiting.mkdir()
        backup.write_bytes(b"PK")
    elif held == "not complete":
        rescue_backup.main(["make", "--app", str(kiln), "--to", str(backup)])
    else:
        waiting.mkdir()

    assert run_record(kiln, waiting, backup) == 1

    expected = {
        "nothing": "No such file",
        "half": "kiln.zip is damaged",
        "not complete": "Not complete, so change nothing",
    }
    assert expected[held] in capsys.readouterr().err
    assert not (kiln / "tests").exists()


def test_the_waiting_folder_stays_outside_the_app(
    kiln: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The holes would go into the repo."""
    waiting = kiln / "waiting"
    waiting.mkdir()

    assert run_record(kiln, waiting, waiting / "kiln.zip") == 1
    assert (
        "Keep the waiting folder outside the app's folder." in capsys.readouterr().err
    )


def test_a_check_with_nothing_to_go_by_says_so(
    kiln: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A pass would mean nothing."""
    assert rescue_repair.main(["check", "--app", str(kiln)]) == 1
    assert "Nothing was written down yet" in capsys.readouterr().err


def test_the_audit_hands_over_to_this_skill() -> None:
    """A yes that nobody acts on leaves every leak open."""
    page = SKILL.parents[1] / "rescue-audit" / "references" / "leaks.md"

    assert f"`{SKILL.parent.name}` skill closes them" in page.read_text(
        encoding="utf-8"
    )
