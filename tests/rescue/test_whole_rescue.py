"""The sample app is audited and repaired while people use it, and nobody notices.

docs/proof/rescue-sample.md says what this shows, and what it can't.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import rescue_repair
import rescue_report
from goblin.approvals.source import Source, Yes
from goblin.approvals.store import record
from goblin.rescue.checks.keys import IN_HISTORY
from goblin.rescue.repair.ledger import OLD_KEY
from goblin.rescue.repair.replay import find_changes

from tests.rescue.live import Host, People, keep_live, read_keys
from tests.rescue.sample import (
    ANSWERS,
    back_up,
    build_app,
    close_door,
    commit,
    git,
    list_leaks,
    run_backend,
    say_yes,
    write_plan,
)

DOORS = (2, 3, 4, 5)
KEYS = {1: "PAYMENTS_SECRET_KEY", 6: "DATABASE_URL", 7: "RESEND_API_KEY"}
ONLY_IN_HISTORY = 8


@pytest.fixture(name="host")
def build_host(tmp_path: Path) -> Host:
    """Return a host that has the sample app live, with the keys from its code."""
    app = tmp_path / "kiln"
    app.mkdir()
    build_app(app)
    host = Host(app, tmp_path / "versions")
    host.opens |= {*read_keys(app).values()}
    host.deploy()
    return host


@pytest.fixture(name="people")
def let_people_in(host: Host) -> Iterator[People]:
    """Keep the app in use until the test ends."""
    with keep_live(host) as people:
        yield people


class Repair:
    """Runs each step the way the skill says, and puts each change online."""

    def __init__(self, host: Host, people: People, waiting: Path) -> None:
        """Remember where everything is."""
        self.host, self.people, self.waiting = host, people, waiting
        self.app = host.app
        self.pulls: dict[int, int] = {}

    def run(self, command: str, *more: str) -> None:
        """Run a command of the repair, which has to end well."""
        where = {
            "--app": self.app,
            "--folder": self.waiting,
            "--backup": self.waiting / "kiln.zip",
            "--plan": self.waiting / "plan.json",
        }
        takes = {
            "record": ("--app", "--folder", "--backup", "--plan"),
            "add-checks": ("--app", "--backup"),
            "agree": ("--folder",),
            "key": ("--app", "--folder", "--backup"),
            "begin": ("--app", "--folder", "--backup"),
            "finish": ("--app", "--folder", "--plan"),
        }[command]
        options = [word for name in takes for word in (name, str(where[name]))]
        assert rescue_repair.main([command, *more, *options]) == 0

    def branch(self, name: str) -> None:
        """Start a change from the newest main branch."""
        git(self.app, "switch", "--quiet", "--create", f"rescue/{name}", "main")

    def merge(self) -> int:
        """Merge the branch, put it online, and wait until people have used it."""
        branch = git(self.app, "branch", "--show-current").strip()
        git(self.app, "switch", "--quiet", "main")
        git(self.app, "merge", "--quiet", "--no-ff", "--no-edit", branch)
        self.host.deploy()
        self.people.wait_for_a_round()
        return self.host.count

    def list_leaks(self, folder: Path) -> list[dict[str, str]]:
        """Audit the app as it is now, and return what's on the list."""
        plan = self.waiting / "plan.json"
        with run_backend(self.app) as backend:
            address = f"http://localhost:{backend.port}"
            list_leaks(self.app, folder, "--address", address, "--plan", str(plan))
        held = (folder / "docs" / "goblin" / "audit.json").read_text(encoding="utf-8")
        return list(json.loads(held)["leaks"])

    def replace_key(self, number: int, name: str) -> None:
        """Replace a key in the order that the script gives."""
        yes = [str(number), "--yes", "msg_1"]
        old = self.host.keys[name]
        new = f"made-up-new-{name}"
        self.host.opens.add(new)
        self.host.settings[name] = new
        self.run("key", *yes, "--done", "new")

        self.branch(f"key-{number}")
        drop_line(self.app, name)
        commit(self.app, "Read the key from the settings")
        self.pulls[number] = self.merge()
        self.run("key", *yes, "--done", "move")

        answer = self.agree_to_turn_off(number)
        self.host.opens.remove(old)
        self.people.wait_for_a_round()
        self.run("key", *yes, "--done", "retire", *answer)
        self.run("key", *yes, "--done", "tidy")

    def agree_to_turn_off(self, number: int) -> tuple[str, str]:
        """Say yes to the page about one old key, in a message of its own."""
        message = f"msg_off_{number}"
        record(self.waiting, OLD_KEY, Yes(message, Source.CHAT))
        return "--message", message

    def close(self, number: int) -> None:
        """Close a door with one change."""
        yes = [str(number), "--yes", "msg_1"]
        self.branch(f"door-{number}")
        self.run("begin", *yes)
        close_door(self.app, number)
        commit(self.app, "Close one door")
        self.run("finish", *yes)
        commit(self.app, "Keep it closed")
        self.pulls[number] = self.merge()


def drop_line(app: Path, name: str) -> None:
    """Take a key out of the code, and the settings file with it once it's empty."""
    for path in (app / "src" / "config.ts", app / ".env"):
        if path.exists():
            lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
            path.write_text("".join(x for x in lines if name not in x), "utf-8")
            if not path.read_text(encoding="utf-8"):
                path.unlink()


def test_nobody_notices_the_rescue(
    host: Host, people: People, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No visit fails from the backup to the report, and every leak is closed."""
    repair = Repair(host, people, tmp_path / "waiting")
    back_up(host.app, repair.waiting)
    (repair.waiting / "plan.json").write_text(write_plan(), encoding="utf-8")
    assert len(repair.list_leaks(repair.waiting)) == 8
    say_yes(repair.waiting)
    repair.run("agree", "--yes", "msg_1")

    repair.branch("checks")
    (host.app / ".gitignore").write_text(".env\n", encoding="utf-8")
    repair.run("record")
    repair.run("add-checks", "--app-name", "Kiln Club")
    commit(host.app, "Check every change")
    repair.merge()

    repair.replace_key(1, KEYS[1])
    for number in DOORS:
        repair.close(number)
    for number in (6, 7):
        repair.replace_key(number, KEYS[number])
    unused = [str(ONLY_IN_HISTORY), "--yes", "msg_1", "--unused"]
    repair.run("key", *unused)
    answer = repair.agree_to_turn_off(ONLY_IN_HISTORY)
    repair.run("key", *unused, "--done", "retire", *answer)
    repair.pulls[ONLY_IN_HISTORY] = repair.pulls[1]

    # The dead keys are still in old commits. Everything else is gone.
    after = repair.list_leaks(tmp_path / "after")
    assert {leak["kind"] for leak in after} == {IN_HISTORY}
    assert len(after) == len(ANSWERS["exposed_keys"])
    fixed = [f"--fixed={number}={pull}" for number, pull in repair.pulls.items()]
    capsys.readouterr()
    folder = ["--folder", str(repair.waiting)]
    assert rescue_report.main(["write", *folder, *fixed]) == 0
    report = capsys.readouterr().out
    assert len(re.findall(r"^- Number \d, in #\d+\.$", report, re.MULTILINE)) == 8
    assert "Still open" not in report

    held = (host.app / "tests/behavior/behavior.json").read_text(encoding="utf-8")
    assert not list(find_changes(host.app, json.loads(held)))
    assert host.count == 9
    assert people.rounds > host.count
    assert not people.failed


def test_people_would_have_noticed(host: Host, people: People) -> None:
    """The run above proves something only if a wrong order fails here."""
    people.wait_for_a_round()
    assert not people.failed

    host.opens.remove(host.keys["PAYMENTS_SECRET_KEY"])
    people.wait_for_a_round()

    assert "PAYMENTS_SECRET_KEY opens nothing" in people.failed


def test_people_notice_a_broken_version(host: Host, people: People) -> None:
    """A door that's closed on everyone counts too."""
    path = host.app / "server" / "main.py"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("if found:", "if False:"), encoding="utf-8")
    commit(host.app, "Close it on everyone")

    host.deploy()
    people.wait_for_a_round()

    assert "a member: GET /api/bookings/1 got 404" in people.failed


def test_a_visitor_that_breaks_says_why(host: Host, people: People) -> None:
    """Waiting for them until the time is up would only say that it's late."""
    people.wait_for_a_round()
    with host.turn:
        del host.keys

    with pytest.raises(AttributeError, match="keys"):
        people.wait_for_a_round()
