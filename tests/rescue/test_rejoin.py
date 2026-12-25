"""A rescued app joins the main path, and new features start at the decision sheet."""

import json
import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import rescue_refactor
import where_was_i
from goblin.interview.answers import read_answers
from goblin.rescue.checks.access import OPEN_TABLE
from goblin.rescue.checks.keys import IN_CODE
from goblin.rescue.rejoin import NotFinishedError, refuse_unfinished
from goblin.state.look import look_in_folder

from tests.github.conftest import fake_github, key
from tests.github.fake import Answer, FakeGitHub, set_pages
from tests.rescue.sample import build_app
from tests.rescue.watched import ONE, PAGE, write_app
from tests.state.apps import (
    TREE,
    put_checks_on_github,
    put_issues_on_github,
    put_on_github,
    put_pulls_on_github,
)

IDEA = "# The idea\n\n## December 24, 2026\n\n**In short:** A pottery club.\n"
CODE = {"tree": [{"path": "app.py", "type": "blob", "sha": "ab"}]}
CLEANING = {"labels": [{"name": "clean-up"}], "body": "", "state": "open"}
SKILL = Path(__file__).parents[2] / "plugin/skills/rescue-repair/SKILL.md"
LEAKS = (OPEN_TABLE, IN_CODE)

__all__ = ["fake_github", "key"]


@pytest.fixture(name="club")
def make_club(tmp_path: Path) -> Path:
    """Return a rescued app with its visits, and the person's words about it."""
    app = write_app(tmp_path / "app", [ONE, PAGE])
    (app / "docs/goblin").mkdir(parents=True)
    (app / "docs/goblin/IDEA.md").write_text(IDEA, encoding="utf-8")
    return app


def wait_in(tmp_path: Path, **notes: Any) -> Path:
    """Write what the audit and the repair left in the waiting folder."""
    home = tmp_path / "waiting" / "docs/goblin"
    home.mkdir(parents=True, exist_ok=True)
    leaks = [{"kind": kind, "what": "It's open.", "where": "app.py"} for kind in LEAKS]
    (home / "audit.json").write_text(json.dumps({"leaks": leaks}), encoding="utf-8")
    (home / "repairs.json").write_text(json.dumps(notes), encoding="utf-8")
    return home.parents[1]


def closed_in(tmp_path: Path) -> Path:
    """Write that both leaks are closed."""
    repairs = {"1": {"closed": True}, "2": {"done": ["new", "move", "retire"]}}
    return wait_in(tmp_path, left_out=[], leaks=repairs)


def join(app: Path, waiting: Path, fake: FakeGitHub) -> int:
    """Run the command the way the skill does."""
    options = ["--app", str(app), "--folder", str(waiting)]
    return rescue_refactor.main(["join", "o/r", *options], api=fake.url)


def where(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    """Ask "where were we" about the repo."""
    capsys.readouterr()
    assert where_was_i.main(["--repo", "o/r"], api=fake.url) == 0
    found: dict[str, Any] = json.loads(capsys.readouterr().out)
    return found


# Joining the main path


def test_where_were_we_names_the_decision_step_afterwards(
    club: Path, tmp_path: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The idea and the interview were for an app that isn't there yet."""
    put_on_github(fake, {})
    assert not look_in_folder(club).interview_done

    assert join(club, closed_in(tmp_path), fake) == 0

    said = capsys.readouterr().out
    idea = (club / "docs/goblin/IDEA.md").read_text(encoding="utf-8")
    assert said.startswith("The app is on the main path. Put docs/goblin/IDEA.md in")
    assert said.endswith(f"\n\n{idea.partition('## Interview answers')[2].strip()}\n\n")

    put_on_github(fake, {"IDEA.md": idea})
    fake.on("GET", TREE, Answer(body=CODE))
    step = where(fake, capsys)
    assert (step["number"], step["step"], step["skill"]) == (3, "Decide", "decide")


def test_the_answers_are_what_the_app_does_today(
    club: Path, tmp_path: Path, fake: FakeGitHub
) -> None:
    """What the code can't show is marked as a guess."""
    put_on_github(fake, {})

    join(club, closed_in(tmp_path), fake)

    idea = (club / "docs/goblin/IDEA.md").read_text(encoding="utf-8")
    assert idea == (
        f"{IDEA}\n## Interview answers\n\n"
        "- **A1. Who it's for:** Everyone it serves today: a stranger. *(App Goblin's "
        "guess)*\n"
        "- **A2. What it must do first:** Keep doing what it does today. The 2 visits "
        "in tests/behavior say what that is. *(App Goblin's guess)*\n"
        "- **A3. What it must never do:** Stop doing something that people use, unless "
        "that was chosen. *(App Goblin's guess)*\n"
        "- **A4. What it remembers:** Nothing in a table that its code sets up. *(from "
        "the app as it is today)*\n"
        "- **A5. Where it runs:** Its code names no address. *(from the app as it is "
        "today)*\n"
        "- **A6. What done looks like:** The new features work, and everything from "
        "before still does. *(App Goblin's guess)*\n"
        "- **A7. What it's built with:** Its code lists no package and no outside "
        "service. *(from the app as it is today)*\n"
    )
    # A later correction goes through the interview, which asks for these topics.
    topics = re.findall(r"^- \*\*A\d\. (.+?):", idea, re.MULTILINE)
    read_answers([{"topic": each, "text": "x", "guess": True} for each in topics])


def test_names_the_parts_of_a_real_app(tmp_path: Path, fake: FakeGitHub) -> None:
    """The sheet doesn't have to ask what's there already."""
    put_on_github(fake, {})
    app = tmp_path / "kiln"
    app.mkdir()
    build_app(app)
    (app / "docs/goblin").mkdir(parents=True)
    (app / "docs/goblin/IDEA.md").write_text(IDEA, encoding="utf-8")

    assert join(app, closed_in(tmp_path), fake) == 0

    idea = (app / "docs/goblin/IDEA.md").read_text(encoding="utf-8")
    assert "Everyone it serves today. *(App" in idea
    assert "Keep doing what it does today. *(App" in idea
    assert "remembers:** bookings, classes, members, messages and payments. *(" in idea
    assert "https://api.kiln-club.example and https://kiln-club.example. *(" in idea
    assert "JavaScript packages, Python packages, " in idea
    assert "and Stripe. *(from the app as it is today)*\n" in idea


# What has to be finished first


BOTH_OPEN = (
    "Number 1 on the list of leaks is still open\n"
    "- Number 2 on the list of leaks is still open"
)


@pytest.mark.parametrize(
    ("notes", "said"),
    [
        ({}, "Nobody said yet which leaks the yes covers"),
        (
            {"left_out": []},
            BOTH_OPEN,
        ),
        (
            {
                "left_out": [],
                "leaks": {"1": {"start": "ab"}, "2": {"done": ["new", "move"]}},
            },
            BOTH_OPEN,
        ),
        (
            {"left_out": [2], "leaks": {"1": {"closed": True}}, "under_way": 1},
            "Number 1 on the list of leaks is still open",
        ),
    ],
)
def test_an_open_leak_comes_before_new_features(
    club: Path, tmp_path: Path, notes: dict[str, Any], said: str
) -> None:
    """Building on it would make the hole bigger."""
    with pytest.raises(NotFinishedError) as stopped:
        refuse_unfinished(club, wait_in(tmp_path, **notes), [])

    start = "New features wait, because the rescue isn't finished:\n- "
    assert str(stopped.value) == f"{start}{said}"


def test_a_leak_that_the_person_left_out_doesnt_hold_them_up(
    club: Path, tmp_path: Path, fake: FakeGitHub
) -> None:
    """They decided that already."""
    put_on_github(fake, {})
    notes = {"left_out": [2], "leaks": {"1": {"closed": True}}, "under_way": None}

    assert join(club, wait_in(tmp_path, **notes), fake) == 0


def test_an_app_without_a_leak_needs_no_yes_to_a_list(
    club: Path, tmp_path: Path, fake: FakeGitHub
) -> None:
    """There was nothing to agree to."""
    put_on_github(fake, {})
    waiting = wait_in(tmp_path)
    (waiting / "docs/goblin/audit.json").write_text('{"leaks": []}', encoding="utf-8")

    assert join(club, waiting, fake) == 0


def test_a_planned_clean_up_has_to_be_finished(
    club: Path, tmp_path: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two epics at once would change the same files."""
    waiting = closed_in(tmp_path)
    text = "function go(a) {\n" + "  if (a) { go() }\n" * 11 + "}\n"
    (club / "page.js").write_text(text, encoding="utf-8")
    assert rescue_refactor.main(["plan", "--app", str(club)]) == 0
    put_on_github(fake, {})

    assert join(club, waiting, fake) == 1
    assert "The clean-up in docs/goblin/epic.json isn't on GitHub." in (
        capsys.readouterr().err
    )

    put_issues_on_github(fake, [CLEANING, CLEANING | {"state": "closed"}])
    assert join(club, waiting, fake) == 1
    assert capsys.readouterr().err.endswith(
        "\n- Issue #1 of the clean-up is still open\n"
    )
    assert (club / "docs/goblin/IDEA.md").read_text(encoding="utf-8") == IDEA

    put_issues_on_github(fake, [CLEANING | {"state": "closed"}])
    assert join(club, waiting, fake) == 0


def test_it_needs_the_persons_words_and_happens_once(
    club: Path, tmp_path: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The app can't say what the person wants with it."""
    put_on_github(fake, {})
    waiting, idea = closed_in(tmp_path), club / "docs/goblin/IDEA.md"
    idea.unlink()
    assert join(club, waiting, fake) == 1
    assert "There's no idea in" in capsys.readouterr().err

    idea.write_text(IDEA, encoding="utf-8")
    assert join(club, waiting, fake) == 0
    held = idea.read_text(encoding="utf-8")
    assert join(club, waiting, fake) == 1
    assert "on the main path already" in capsys.readouterr().err
    assert idea.read_text(encoding="utf-8") == held


# Where were we, on the way there


def test_a_clean_up_goes_on_at_its_next_issue(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """An issue from before the rescue isn't work that anybody agreed to."""
    put_on_github(fake, {})
    fake.on("GET", TREE, Answer(body=CODE))
    before = {"state": "open", "body": "", "labels": [{"name": "bug"}]}
    put_issues_on_github(fake, [before, CLEANING])
    for number in (1, 2):
        set_pages(fake, f"/repos/o/r/issues/{number}/sub_issues", [])

    step = where(fake, capsys)
    assert (step["step"], step["skill"]) == ("Build", "drain-lane")
    assert step["where"] == "https://github.com/o/r/issues/2"

    put_pulls_on_github(fake, [{"number": 7}])
    assert where(fake, capsys)["step"] == "Open pull request"


def test_a_clean_up_whose_epic_is_still_open_goes_back_to_the_drain(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every issue in it is closed, and somebody still has to hand it over."""
    put_on_github(fake, {})
    fake.on("GET", TREE, Answer(body=CODE))
    epic = {"labels": [*CLEANING["labels"], {"name": "epic"}], "state": "open"}
    child = CLEANING | {"state": "closed", "number": 2}
    put_issues_on_github(
        fake, [CLEANING | epic | {"sub_issues_summary": {"total": 1}}, child]
    )
    set_pages(fake, "/repos/o/r/issues/1/sub_issues", [child])

    step = where(fake, capsys)

    assert step["where"] == "https://github.com/o/r/issues/1"
    assert step["skill"] == "drain-lane"


def test_a_finished_clean_up_leads_onto_the_path(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Starting the audit again would lose everything that's done."""
    put_on_github(fake, {})
    fake.on("GET", TREE, Answer(body=CODE))
    put_issues_on_github(fake, [CLEANING | {"state": "closed"}])

    step = where(fake, capsys)

    assert (step["step"], step["skill"]) == ("Rescue", "rescue-repair")
    assert step["why"].startswith("The clean-up is finished")


def test_an_old_issue_doesnt_begin_a_rescue(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its main may be red, and nothing is touched before there's a backup."""
    put_on_github(fake, {})
    fake.on("GET", TREE, Answer(body=CODE))
    put_checks_on_github(fake, "failure")
    put_issues_on_github(fake, [{"state": "open", "body": "", "labels": []}])

    assert where(fake, capsys)["skill"] == "rescue-audit"


def test_after_the_plan_the_epic_comes_and_not_the_look(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Closed issues of a clean-up don't mean that the features are built."""
    names = ("IDEA.md", "DECISIONS.md", "SPEC.md", "SCOPE.md")
    put_on_github(fake, dict.fromkeys(names, f"{IDEA}\n## Interview answers\n\nx\n"))
    put_issues_on_github(fake, [CLEANING | {"state": "closed"}])

    assert where(fake, capsys)["step"] == "Epic"

    built = {"state": "closed", "body": "", "labels": []}
    put_issues_on_github(fake, [CLEANING | {"state": "closed"}, built])
    assert where(fake, capsys)["step"] == "Look"


# What the skill says about it


def test_the_skill_shows_a_command_that_works() -> None:
    """And it leaves the interview's questions out."""
    text = SKILL.read_text(encoding="utf-8")
    ((line),) = re.findall(r'scripts/rescue_refactor\.py" (.+)', text)

    options = rescue_refactor.build_parser().parse_args(
        shlex.split(line.replace("OWNER/REPO", "o/r"))
    )

    assert options.run is rescue_refactor.run_join
    assert "## 7. Go on to new features\n" in text
    page = SKILL.with_name("references") / "refactor.md"
    assert "(../SKILL.md#7-go-on-to-new-features)" in page.read_text(encoding="utf-8")
