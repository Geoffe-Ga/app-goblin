"""A leaked key is replaced in the order that cuts off the fewest people."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from itertools import chain
from pathlib import Path

import approvals
import pytest
import rescue_repair
from goblin.rescue.files import App
from goblin.rescue.repair import ledger
from goblin.rescue.repair.behavior import record
from goblin.rescue.repair.keys import has_phone_app

from tests.rescue.sample import back_up, build_app, list_leaks, say_yes, write_plan

# Their numbers on the list, when only the keys were looked at.
DOWNLOADED, DATABASE, MAIL, IN_HISTORY = "1", "2", "3", "4"
CONFIG = "src/config.ts"
Printed = pytest.CaptureFixture[str]


@dataclass
class Rescue:
    """A sample app whose list of leaks has a yes."""

    app: Path
    waiting: Path
    backup: Path
    printed: Printed

    def run(self, command: str, *more: str) -> tuple[int, str]:
        """Run a command of the repair, and return its number and its words."""
        code = rescue_repair.main([command, "--folder", str(self.waiting), *more])
        said = self.printed.readouterr()
        return code, said.err if code else said.out

    def key(self, number: str, *more: str) -> tuple[int, str]:
        """Ask what comes next for a key."""
        yes = ["--yes", "msg_1", "--backup", str(self.backup)]
        return self.run("key", number, "--app", str(self.app), *yes, *more)

    def finish(self, number: str, *steps: str) -> str:
        """Finish steps one after another, and return what comes next."""
        said = ""
        for step in steps:
            answer = self.say_yes_to(number) if step == "retire" else []
            code, said = self.key(number, "--done", step, *answer)
            assert code == 0, said
        return said

    def say_yes_to(self, number: str) -> list[str]:
        """Say yes to turning one key off, in a message of its own."""
        return self.record(f"msg_off_{number}")

    def record(self, message: str) -> list[str]:
        """Keep a message as the yes to the page that was shown last."""
        kept = ["--message", message, "--from", "chat"]
        folder = ["--folder", str(self.waiting)]
        code = approvals.main(["record", "old-key", *folder, *kept])
        assert code == 0, self.printed.readouterr().err
        self.printed.readouterr()
        return ["--message", message]

    def drop_the_key(self) -> None:
        """Take the first key out of the code, the way a repair would."""
        path = self.app / CONFIG
        lines = path.read_text(encoding="utf-8").splitlines()
        kept = [line for line in lines if "PAYMENTS_SECRET_KEY" not in line]
        path.write_text("\n".join(kept), encoding="utf-8")


@pytest.fixture(name="rescue")
def start_rescue(tmp_path: Path, capsys: Printed) -> Rescue:
    """Return the sample app with its backup, its list of leaks and a yes."""
    app, waiting = tmp_path / "kiln", tmp_path / "waiting"
    app.mkdir()
    build_app(app)
    backup = back_up(app, waiting)
    record(app, write_plan())
    list_leaks(app, waiting)
    say_yes(waiting)
    rescue = Rescue(app, waiting, backup, capsys)
    assert not rescue_repair.main(["agree", "--folder", str(waiting), "--yes", "msg_1"])
    capsys.readouterr()
    return rescue


def next_step(said: str) -> str:
    """Return the step that the words name."""
    (step,) = re.findall(r"^Next for .+: (\w+)$", said, re.MULTILINE)
    return str(step)


def test_the_old_key_is_turned_off_after_everything_has_moved(rescue: Rescue) -> None:
    """Nobody is cut off by the steps before it, and each one has its undo."""
    code, said = rescue.key(DOWNLOADED)
    assert code == 0
    assert said.startswith("Next for PAYMENTS_SECRET_KEY (a Stripe key): new\n")
    assert "so the site has to ask the server" not in said
    assert "\n**How to undo it:** Delete the new key." in said
    assert said.endswith("\nAfter that: move, retire, tidy.\n")

    said = rescue.finish(DOWNLOADED, "new")
    assert next_step(said) == "move"
    assert "so the site has to ask the server" in said
    assert "The old key still works." in said

    rescue.drop_the_key()
    said = rescue.finish(DOWNLOADED, "move")
    assert next_step(said) == "retire"
    assert "\n- Anything outside this code that uses the same key" in said
    assert "- Everyone" not in said
    assert "Should the old key be turned off now?" in said
    assert "This can't be undone." in said

    said = rescue.finish(DOWNLOADED, "retire")
    assert next_step(said) == "tidy"
    assert "I recommend leaving them." in said
    assert "After that" not in said
    said = rescue.finish(DOWNLOADED, "tidy")
    assert said == "Everything is done for PAYMENTS_SECRET_KEY (a Stripe key).\n"
    assert rescue.key(DOWNLOADED, "--done", "tidy") == (1, said)


@pytest.mark.parametrize("step", ["move", "release", "retire", "tidy"])
def test_no_step_goes_ahead_of_its_turn(rescue: Rescue, step: str) -> None:
    """Turning the old key off first would stop the app."""
    assert rescue.key(DOWNLOADED, "--done", step, "--message", "msg_2") == (
        1,
        'The next step for PAYMENTS_SECRET_KEY (a Stripe key) is "new", and not '
        f'"{step}".\n',
    )
    assert next_step(rescue.key(DOWNLOADED)[1]) == "new"


def test_a_key_hasnt_moved_while_the_code_holds_it(rescue: Rescue) -> None:
    """The next step would cut everyone off."""
    rescue.finish(DOWNLOADED, "new")

    code, said = rescue.key(DOWNLOADED, "--done", "move")

    assert code == 1
    assert said == (
        "PAYMENTS_SECRET_KEY (a Stripe key) is still in the code or in what visitors "
        "download, so this step isn't done: src/config.ts, line 4.\n"
    )
    assert next_step(rescue.key(DOWNLOADED)[1]) == "move"


def test_a_move_that_breaks_the_app_isnt_done(rescue: Rescue) -> None:
    """People still use it."""
    rescue.finish(DOWNLOADED, "new")
    rescue.drop_the_key()
    (rescue.app / "server" / "schema.sql").write_text("", encoding="utf-8")

    code, said = rescue.key(DOWNLOADED, "--done", "move")

    assert code == 1
    assert said.startswith("The app does something else than before:\n- ")
    assert next_step(rescue.key(DOWNLOADED)[1]) == "move"


def test_old_phone_versions_are_counted_before_the_key_goes(rescue: Rescue) -> None:
    """They stay on people's phones."""
    (rescue.app / "ios").mkdir()
    (rescue.app / "ios" / "Podfile").write_text("", encoding="utf-8")

    said = rescue.finish(DOWNLOADED, "new")
    assert said.endswith("\nAfter that: release, retire, tidy.\n")
    rescue.drop_the_key()
    said = rescue.finish(DOWNLOADED, "move")
    assert next_step(said) == "release"
    assert "go on using the old key, so leave that on" in said

    said = rescue.finish(DOWNLOADED, "release")
    assert next_step(said) == "retire"
    assert (
        "\n- Everyone who still has an old version of the phone app.\n- Anything "
        "outside" in said
    )
    assert "Look up in the store how many people still have an old version" in said


def test_the_person_knows_best_whether_people_have_a_phone_app(rescue: Rescue) -> None:
    """A folder for one can be there from the start and never be used."""
    (rescue.app / "Podfile").write_text("", encoding="utf-8")
    assert "release" in rescue.key(DOWNLOADED)[1]
    assert "release" not in rescue.key(DOWNLOADED, "--no-phones")[1]
    assert "release" not in rescue.key(DOWNLOADED)[1]
    assert "release" in rescue.key(DATABASE, "--phones")[1]


def move_the_key(rescue: Rescue) -> None:
    """Do everything that comes before turning the first key off."""
    rescue.finish(DOWNLOADED, "new")
    rescue.drop_the_key()
    rescue.finish(DOWNLOADED, "move")


def test_turning_it_off_takes_a_yes_of_its_own(rescue: Rescue) -> None:
    """The yes to the list was about closing leaks, and this can't be undone."""
    move_the_key(rescue)
    page = rescue.waiting / "docs" / "goblin" / "OLD_KEY_1.md"
    assert page.read_text(encoding="utf-8") == (
        "# Turn off the old key?\n\n"
        "It's number 1 on the list: PAYMENTS_SECRET_KEY (a Stripe key). These are cut "
        "off when it's turned off:\n\n"
        "- Anything outside this code that uses the same key, like a script, an "
        "automation or a helper's computer.\n\n"
        "This can't be undone. Should the old key be turned off now?\n"
    )

    code, said = rescue.key(DOWNLOADED, "--done", "retire")
    assert (code, said[:41]) == (1, "Turning a key off can't be undone, so it ")
    never_asked = rescue.key(DOWNLOADED, "--done", "retire", "--message", "msg_2")
    assert never_asked == (1, "No old-key yes is recorded. Show it and ask.\n")
    answer = rescue.say_yes_to(DOWNLOADED)
    code, said = rescue.key(DOWNLOADED, "--done", "retire", "--message", "msg_2")
    assert (code, said[:35]) == (1, "The record points to another messag")
    assert next_step(rescue.key(DOWNLOADED)[1]) == "retire"

    code, said = rescue.key(DOWNLOADED, "--done", "retire", *answer)
    assert (code, next_step(said)) == (0, "tidy")
    held = rescue.waiting / "docs" / "goblin" / "repairs.json"
    repair = json.loads(held.read_text(encoding="utf-8"))["leaks"][DOWNLOADED]
    assert repair == {
        "done": ["new", "move", "retire"],
        "turned_off_after": "msg_off_1",
    }


def test_the_yes_to_the_list_turns_nothing_off(rescue: Rescue) -> None:
    """It was given before anyone said who would be cut off."""
    move_the_key(rescue)

    code, said = rescue.key(DOWNLOADED, "--done", "retire", *rescue.record("msg_1"))

    assert (code, said[:41]) == (1, "That message said yes to something else. ")
    assert next_step(rescue.key(DOWNLOADED)[1]) == "retire"


def test_a_yes_turns_off_one_key(rescue: Rescue) -> None:
    """Each key cuts off other people."""
    rescue.key(MAIL, "--misused")
    answer = rescue.say_yes_to(MAIL)
    assert rescue.key(MAIL, "--done", "retire", *answer)[0] == 0

    rescue.key(DATABASE, "--misused")
    code, said = rescue.key(DATABASE, "--done", "retire", *answer)
    assert (code, said[:41]) == (1, "The old-key yes didn't cover OLD_KEY_2.md")
    rescue.record(answer[1])
    code, said = rescue.key(DATABASE, "--done", "retire", *answer)
    assert (code, said[:41]) == (1, "That message said yes to something else. ")


def test_a_yes_covers_only_the_people_it_named(rescue: Rescue) -> None:
    """More of them would be cut off than the person knew."""
    move_the_key(rescue)
    answer = rescue.say_yes_to(DOWNLOADED)

    late = ["--misused", "--phones", "--done", "retire"]
    code, said = rescue.key(DOWNLOADED, *late, *answer)

    assert (code, said[:42]) == (1, "OLD_KEY_1.md changed after the old-key yes")


def test_a_key_that_is_misused_goes_first(rescue: Rescue) -> None:
    """It waits for no list and no backup, and still for a yes."""
    app = ["--app", str(rescue.app)]
    code, said = rescue.run("key", MAIL, *app, "--misused")
    assert code == 0
    assert next_step(said) == "retire"
    assert "I recommend turning it off right away" in said
    assert "\n- Everyone who uses the app: the part that needs this key stops" in said
    assert "Should the old key be turned off now?" in said
    assert said.endswith("\nAfter that: new, move, tidy.\n")

    retire = ["--done", "retire"]
    assert rescue.run("key", MAIL, *app, *retire)[0] == 1
    assert rescue.run("key", MAIL, *app, *retire, "--message", "msg_2")[0] == 1
    list_yes = rescue.record("msg_1")
    assert rescue.run("key", MAIL, *app, *retire, *list_yes)[0] == 1
    rescue.run("key", MAIL, *app)
    answer = rescue.say_yes_to(MAIL)
    code, said = rescue.run("key", MAIL, *app, *retire, *answer)
    assert (code, next_step(said)) == (0, "new")


def test_a_misused_key_needs_the_list_again_once_its_off(rescue: Rescue) -> None:
    """Only turning it off was urgent, and the rest changes the app."""
    app = ["--app", str(rescue.app)]
    rescue.run("key", MAIL, *app, "--misused")
    rescue.finish(MAIL, "retire")

    for more in ("", "--misused", "--done new"):
        code, said = rescue.run("key", MAIL, *app, *more.split())
        assert (code, said[:28]) == (1, "Give the person's yes to the")

    rescue.run("agree", "--yes", "msg_1", "--but", MAIL)
    code, said = rescue.key(MAIL, "--done", "new")
    assert (code, said[:28]) == (1, "The person left number 3 out")
    rescue.run("agree", "--yes", "msg_1")
    assert next_step(rescue.finish(MAIL, "new")) == "move"


def test_a_key_that_the_code_holds_is_in_use(rescue: Rescue) -> None:
    """The person may not know what their app still needs."""
    code, said = rescue.key(MAIL, "--unused")

    assert code == 1
    assert said.startswith("The code still holds RESEND_API_KEY")
    assert "run this again with --no-unused" in said
    assert next_step(rescue.key(MAIL)[1]) == "new"


def test_two_commands_never_write_at_once(rescue: Rescue) -> None:
    """The second would write over what the first one noted."""
    home = rescue.waiting / "docs" / "goblin"
    before = (home / "repairs.json").read_bytes()
    draft = home / "repairs.json.new"
    draft.write_text("", encoding="utf-8")

    code, said = rescue.key(MAIL)

    assert (code, said[:41]) == (1, "Another repair command is writing its not")
    assert (home / "repairs.json").read_bytes() == before
    assert draft.exists()
    draft.unlink()
    assert rescue.key(MAIL)[0] == 0
    assert not draft.exists()


def test_a_damaged_note_about_another_leak_is_never_copied(rescue: Rescue) -> None:
    """It would look as good as the notes around it."""
    home = rescue.waiting / "docs" / "goblin"
    damaged = '{"leaks": {"2": {"done": 1}}}'
    (home / "repairs.json").write_text(damaged, encoding="utf-8")

    with pytest.raises(ledger.LedgerError, match=r"^repairs\.json is damaged\."):
        ledger.write_repair(rescue.waiting, 1, {})

    assert (home / "repairs.json").read_text(encoding="utf-8") == damaged
    assert not (home / "repairs.json.new").exists()


def test_what_was_said_about_a_key_can_be_taken_back(rescue: Rescue) -> None:
    """The person looks again, and it's not what they thought."""
    assert next_step(rescue.key(MAIL, "--misused")[1]) == "retire"
    assert next_step(rescue.key(MAIL, "--no-misused")[1]) == "new"
    assert next_step(rescue.key(IN_HISTORY, "--unused")[1]) == "retire"
    assert next_step(rescue.key(IN_HISTORY, "--no-unused")[1]) == "new"


def test_a_phone_app_is_cut_off_when_a_misused_key_goes(rescue: Rescue) -> None:
    """The person hears it before they answer."""
    said = rescue.key(DOWNLOADED, "--misused", "--phones")[1]

    assert "\n- Everyone with the phone app, until they have a new version.\n" in said


def test_a_key_that_nothing_uses_needs_no_new_one(rescue: Rescue) -> None:
    """It's only in an old commit, and it still opens something."""
    said = rescue.key(IN_HISTORY)[1]
    assert next_step(said) == "new"
    assert "ask the person first whether anything still uses it" in said

    said = rescue.key(IN_HISTORY, "--unused")[1]
    assert next_step(said) == "retire"
    assert "- Everyone" not in said
    assert said.endswith("\nAfter that: tidy.\n")
    assert "ask the person first" not in rescue.key(DATABASE)[1]


def test_no_step_prints_a_key(rescue: Rescue) -> None:
    """What's printed ends up in a chat."""
    code = "\n".join(
        (rescue.app / name).read_text(encoding="utf-8") for name in (CONFIG, ".env")
    )
    values = re.findall(r"[\w-]*[0-9a-f]{40}", code)
    assert len(values) == 4

    said = "".join(
        rescue.key(number, *more.split())[1]
        for number in (DOWNLOADED, DATABASE, MAIL, IN_HISTORY)
        for more in ("", "--done new", "--done move", "--misused")
    )

    assert not [value for value in values if value in said]


def test_a_leak_that_was_left_out_waits(rescue: Rescue) -> None:
    """The yes didn't cover it."""
    code, said = rescue.run("agree", "--yes", "msg_1", "--but", "3", "--but", "2")
    assert (code, said) == (0, "The yes covers 1, 4. These wait: 2, 3.\n")

    assert rescue.key(DOWNLOADED)[0] == 0
    code, said = rescue.key(MAIL)
    assert (code, said[:44]) == (1, "The person left number 3 out, so it waits. A")
    assert rescue.run("agree", "--yes", "msg_1") == (0, "The yes covers 1, 2, 3, 4.\n")
    assert rescue.key(MAIL)[0] == 0


def change_the_list(rescue: Rescue) -> None:
    """Run the audit again after the yes, with another app."""
    page = rescue.waiting / "docs" / "goblin" / "LEAKS.md"
    page.write_text("# Another list\n", encoding="utf-8")


def forget_what_was_agreed(rescue: Rescue) -> None:
    """Lose the numbers that the yes covers."""
    (rescue.waiting / "docs" / "goblin" / "repairs.json").unlink()


def damage(name: str, text: str) -> Callable[[Rescue], None]:
    """Put something else into a file of the plan."""

    def put(rescue: Rescue) -> None:
        path = rescue.waiting / "docs" / "goblin" / name
        path.write_text(text, encoding="utf-8")

    return put


@pytest.mark.parametrize(
    "change, problem",
    [
        (change_the_list, "LEAKS.md changed after the leaks yes."),
        (forget_what_was_agreed, "Say first which leaks the yes covers"),
        (damage("repairs.json", "{"), "repairs.json is damaged."),
        (damage("repairs.json", "[]"), "repairs.json is damaged."),
        (damage("repairs.json", '{"leaks": 1}'), "repairs.json is damaged."),
        (damage("repairs.json", '{"leaks": {"1": 1}}'), "repairs.json is damaged."),
        (
            damage("repairs.json", '{"left_out": [], "leaks": {"1": {"done": 1}}}'),
            "repairs.json is damaged.",
        ),
        (damage("audit.json", "{"), "audit.json isn't as rescue_audit.py wrote it."),
        (damage("audit.json", '{"leaks": [1]}'), "audit.json isn't as"),
    ],
)
def test_nothing_starts_without_a_yes_that_counts(
    rescue: Rescue, change: Callable[[Rescue], None], problem: str
) -> None:
    """The message says what to do about it."""
    change(rescue)

    code, said = rescue.key(DOWNLOADED)

    assert code == 1
    assert said.startswith(problem)


def test_a_wrong_number_is_named(rescue: Rescue) -> None:
    """Another leak would be closed."""
    wrong = (1, "There's no number 5 on the list of leaks.\n")
    assert rescue.key("5") == wrong
    assert rescue.key("5", "--misused") == wrong
    assert rescue.run("agree", "--yes", "msg_1", "--but", "5") == wrong


def test_only_a_key_goes_in_this_order(rescue: Rescue) -> None:
    """The other leaks have nothing to turn off."""
    path = rescue.waiting / "docs" / "goblin" / "audit.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    held["leaks"][0]["kind"] = "open table"
    path.write_text(json.dumps(held), encoding="utf-8")

    assert rescue.key(DOWNLOADED) == (
        1,
        "Number 1 isn't a key. This order is only for keys.\n",
    )


@pytest.mark.parametrize("missing", ["--yes", "--backup"])
def test_the_yes_and_the_backup_come_first(rescue: Rescue, missing: str) -> None:
    """Without them, nothing in the app may change."""
    parts = {"--yes": "msg_1", "--backup": str(rescue.backup)}
    del parts[missing]
    given = chain.from_iterable(parts.items())

    code, said = rescue.run("key", DOWNLOADED, "--app", str(rescue.app), *given)

    assert (code, said[:28]) == (1, "Give the person's yes to the")


def test_a_damaged_backup_stops_it(rescue: Rescue) -> None:
    """There would be no way back."""
    rescue.backup.write_bytes(b"PK")

    code, said = rescue.key(DOWNLOADED)

    assert (code, said[:19]) == (1, "kiln.zip is damaged")


@pytest.mark.parametrize(
    "name, text, found",
    [
        ("android/app/src/main/AndroidManifest.xml", "", True),
        ("ios/Kiln.xcodeproj/project.pbxproj", "", True),
        ("capacitor.config.ts", "", True),
        ("package.json", '{"dependencies": {"expo": "52.0.0"}}', True),
        ("app/package.json", '{"dependencies": {"react-native" : "0.76.0"}}', True),
        ("package.json", '{"name": "expo-of-pots"}', False),
        ("notes.md", '"expo": yes', False),
        ("src/Podfile.md", "", False),
    ],
)
def test_a_phone_app_is_seen_in_the_code(name: str, text: str, found: bool) -> None:
    """It decides whether there are old versions out there."""
    assert has_phone_app(App(texts={name: text}, names=[name])) is found
