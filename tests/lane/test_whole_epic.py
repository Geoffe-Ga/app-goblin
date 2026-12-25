"""An epic of five issues ships after one yes, on a new machine for every act.

It's a dry run against a pretend GitHub. A real repo has to show the rest.
"""

import itertools
import json
from pathlib import Path
from typing import Any

import pytest

from tests.epic.conftest import change, issue
from tests.lane.conftest import Ask
from tests.lane.fake_app import FakeApp, Pull
from tests.lane.test_open_and_merge import TEXT
from tests.lane.test_park import FAILED
from tests.safety.git_repo import Repo

# What the checks and the review say to each push for an issue. The last one repeats.
# On GitHub the epic is #1, so E1.1 is #2.
SAYS = {2: ["COMMENTS"], 3: ["CHANGES_REQUESTED", "LGTM"], 4: ["failure"]}
PARKED, AFTER_IT = 4, 5


def make_five(held: dict[str, Any]) -> None:
    """Plan one epic of five issues, where the fourth builds on the third."""
    epic = held["epics"][0]
    model = issue(held, "E1.1") | {"makes": [], "context": "The page is empty."}
    epic["issues"] = [
        model | {"id": f"E1.{place}", "title": f"feat(booking): do part {place}"}
        for place in range(1, 6)
    ]
    epic["issues"][3]["after"] = ["E1.3"]
    epic["issues"][4]["builds"] = ["booking", "staff-sign-in"]
    held["epics"] = [epic]


@pytest.fixture(name="app")
def make_bigger_app(app: Path) -> Path:
    """Plan five issues in place of the example's three."""
    change(app, make_five)
    return app


class Thread:
    """One act of a thread that has nothing but GitHub, the skill and its machine."""

    def __init__(self, run: Ask, clone: Repo, folder: Path) -> None:
        """Start on a new machine."""
        self.run, self.clone, self.folder = run, clone, folder

    def act(self, found: dict[str, Any]) -> None:
        """Do what the step says, and stop right after it."""
        acts = {
            "build": self.build,
            "fix": self.fix,
            "merge": self.merge,
            "park": self.park,
        }
        acts[found["step"]](found)

    def build(self, found: dict[str, Any]) -> None:
        """Write a part, finish it, or open its pull request."""
        number = found["issue"]
        started = self.run("start", number, "--folder", self.clone.root)
        if started["is_new"]:
            self.write(f"part{number}.py", "HALF = True\n")
            self.run("save", "--folder", self.clone.root)
        elif started["unfinished"]:
            self.write(f"part{number}.py", "HALF = False\n")
            self.clone.commit()
            self.run("push", "--folder", self.clone.root)
        else:
            text = self.write("text.md", TEXT.replace("#2", f"#{number}"))
            self.run("open", number, "--title", "Do it", "--body-file", text)

    def fix(self, found: dict[str, Any]) -> None:
        """Change something, and push once."""
        self.run("start", found["issue"], "--folder", self.clone.root)
        self.write("fix.py", f"TRY = '{found['commit']}'\n")
        self.clone.commit()
        self.run("push", "--folder", self.clone.root)

    def merge(self, found: dict[str, Any]) -> None:
        """Merge through the gate."""
        self.run("merge", found["pull_request"], "--folder", self.clone.root)

    def park(self, found: dict[str, Any]) -> None:
        """Say what was tried."""
        words = self.write("tried.md", "Three ways to do it, and none worked.\n")
        number = found["pull_request"]
        self.run("park", number, "--because", "tries", "--body-file", words)

    def write(self, name: str, text: str) -> Path:
        """Write a file, in the clone when it's code."""
        path = (self.clone.root if name.endswith(".py") else self.folder) / name
        path.write_text(text, encoding="utf-8")
        return path


class Lane:
    """The whole lane, with GitHub's part in it."""

    def __init__(self, filed: FakeApp, run: Ask, clone: Repo, folder: Path) -> None:
        """Begin with a filed epic and nobody at work."""
        self.filed, self.run, self.first, self.folder = filed, run, clone, folder
        self.machines = itertools.count()
        self.says = SAYS.copy()
        filed.has_real_branches = True

    def go(self, *ends: str) -> dict[str, Any]:
        """Act until one of these steps comes, on a new machine each time."""
        for _ in range(60):
            found: dict[str, Any] = self.run("step", "--epic", 1)
            if found["step"] in ends:
                return found
            if found["step"] == "wait":
                self.look_at(self.filed.pulls[found["pull_request"] - 101])
            else:
                Thread(self.run, self.new_machine(), self.folder).act(found)
                self.filed.follow_pushes()
            active = [each for each in self.filed.pulls if self.is_active(each)]
            assert len(active) <= 1
        raise AssertionError(f"It never came to {ends}.")

    def new_machine(self) -> Repo:
        """Clone the app into a new folder."""
        root = self.folder / f"machine{next(self.machines)}"
        there = self.first.git("remote", "get-url", "origin")
        self.first.git("clone", "--quiet", "--branch=main", there, str(root))
        clone = Repo.__new__(Repo)
        clone.root = root
        return clone

    def look_at(self, pull: Pull) -> None:
        """Do what GitHub and the reviewer do with a push."""
        said = self.says.get(int(pull.branch.removeprefix("lane/")), ["LGTM"])
        verdict = said[min(len(pull.before), len(said) - 1)]
        if verdict == "failure":
            pull.checks = FAILED
        else:
            pull.pass_checks(verdict)

    @staticmethod
    def is_active(pull: Pull) -> bool:
        """Say whether a pull request is open and not parked."""
        sent = pull.sent()
        return sent["state"] == "open" and not sent["draft"]


def test_an_epic_of_five_ships_with_one_issue_parked(
    filed: FakeApp,
    run: Ask,
    clone: Repo,
    tmp_path: Path,
) -> None:
    """Nobody is asked anything until all that can be built is merged."""
    lane = Lane(filed, run, clone, tmp_path)

    found = lane.go("stuck", "ask", "hand over")

    waits = {each["issue"]: each["why"] for each in found["skipped"]}
    assert (found["step"], [*waits]) == ("stuck", [PARKED, AFTER_IT])
    is_open = {each["number"] for each in filed.issues[:6] if each["state"] == "open"}
    assert is_open == {1, PARKED, AFTER_IT}

    # The person decided, and now it works.
    lane.says[PARKED] = ["failure"] * 3 + ["LGTM"]
    run("unpark", PARKED)
    lane.go("hand over")
    note = {"done": ["All of it."], "open": [], "tried": [], "next": "Launch it."}
    draft = tmp_path / "note.json"
    draft.write_text(json.dumps(note), encoding="utf-8")
    assert run("hand-over", 1, "--note", draft)["closed"] is True

    # Each issue had one pull request, and each push one run of the checks.
    pushes = {pull.branch: len(pull.before) + 1 for pull in filed.pulls}
    expected = {f"lane/{number}": 1 for number in range(2, 7)}
    assert pushes == expected | {"lane/3": 2, "lane/4": 4}
    names = clone.git("ls-remote", "--heads", "origin")
    assert "-saved" not in names
    parts = Repo.git(lane.new_machine(), "ls-files", "part*").split()
    assert parts == [f"part{number}.py" for number in range(2, 7)]
