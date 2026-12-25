"""The plan is filed once, however many times the script runs."""

import json
from pathlib import Path
from typing import Any

import approvals
import file_epic
import pytest

from tests.epic.conftest import change, issue, planning, write
from tests.epic.fake_repo import FakeRepo
from tests.github.fake import FakeGitHub

MESSAGE = "msg_01AbCdEf"
IN_ORDER = ["E1", "E1.1", "E1.2", "E2", "E2.1"]


@pytest.fixture(name="repo")
def make_repo(fake: FakeGitHub, app: Path, monkeypatch: pytest.MonkeyPatch) -> FakeRepo:
    """Make a repo that holds the plan, after the person said yes to it."""
    repo = FakeRepo(fake)
    monkeypatch.setattr(fake, "answer", repo.answer)
    agree(app, repo)
    return repo


def agree(app: Path, repo: FakeRepo) -> None:
    """Show the list as it is now, take a yes to it and merge it."""
    folder = ["--folder", str(app)]
    said = ["--message", MESSAGE, "--from", "chat"]
    assert write(app) == 0
    assert file_epic.main(["show", *folder]) == 0
    assert approvals.main(["record", "epic", *folder, *said]) == 0
    repo.hold(app)


def file(app: Path, repo: FakeRepo, message: str = MESSAGE) -> int:
    """Run the script the way the skill does."""
    repo.fake.received.clear()
    command = ["file", "o/r", "--folder", str(app), "--message", message]
    return file_epic.main(command, api=repo.fake.url)


def ids(repo: FakeRepo) -> list[str]:
    """Return the ID that each issue carries, by its number."""
    return [
        each["body"]
        .partition("\n")[0]
        .removeprefix("<!-- goblin:")
        .removesuffix(" -->")
        for each in repo.issues
    ]


def test_files_every_epic_and_issue_in_order(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each one gets the labels that a picker looks for."""
    capsys.readouterr()
    assert file(app, repo) == 0

    assert capsys.readouterr().out == (
        "Filed: E1 (#1), E1.1 (#2), E1.2 (#3), E2 (#4), E2.1 (#5).\n"
    )
    assert ids(repo) == IN_ORDER
    assert [
        (each["title"], [label["name"] for label in each["labels"]])
        for each in repo.issues
    ] == [
        ("epic: Book a visit", ["epic", "epic:E1"]),
        (
            "feat(booking): send a made-up visit from the page to the server",
            ["agent-ready", "epic:E1", "P2", "tracer-code"],
        ),
        (
            "feat(booking): offer only the times that are free",
            ["agent-ready", "epic:E1", "P2"],
        ),
        ("epic: Sign in as staff", ["epic", "epic:E2"]),
        (
            "feat(sign-in): keep the list of visits behind a sign-in",
            ["agent-ready", "epic:E2", "P2"],
        ),
    ]
    assert repo.children == {1: [2, 3], 4: [5]}
    assert repo.labels["epic:E2"] == {
        "name": "epic:E2",
        "color": "c5def5",
        "description": "Sign in as staff",
    }
    assert sorted(repo.labels) == [
        "P2",
        "agent-ready",
        "epic",
        "epic:E1",
        "epic:E2",
        "tracer-code",
    ]


def test_an_issue_names_the_others_by_their_numbers(app: Path, repo: FakeRepo) -> None:
    """GitHub links those, and an ID says nothing to a stranger."""
    file(app, repo)

    body = repo.carrying("E2.1")["body"]
    assert "\n## Role\n\nYou're a senior Python engineer who knows" in body
    assert "- **Epic:** #4, Sign in as staff\n" in body
    assert "- **Must be merged first:** #2, #3\n" in body
    assert "# feat(sign-in)" not in body
    first = repo.carrying("E1.1")["body"]
    assert "- **Must be merged first:** nothing, because this one comes" in first
    assert repo.carrying("E1")["body"].startswith(
        "<!-- goblin:E1 -->\nA customer books a free time from a phone"
    )


def test_filing_twice_creates_nothing_new(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The second run changes nothing on GitHub at all."""
    file(app, repo)
    capsys.readouterr()

    assert file(app, repo) == 0
    assert not repo.fake.changes()
    assert capsys.readouterr().out == (
        "Filed before, and left as it is: E1 (#1), E1.1 (#2), E1.2 (#3), E2 (#4), "
        "E2.1 (#5).\n"
    )


def test_a_run_cut_off_anywhere_carries_on_without_repeating(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub fails after no change, after one, and so on up to the last."""
    file(app, repo)
    whole = json.dumps([repo.issues, repo.children, repo.labels], sort_keys=True)
    changes = len(repo.fake.changes())
    assert changes == 14

    for cut in range(changes):
        repo.issues, repo.children, repo.labels = [], {}, {}
        repo.fails_after = cut
        assert file(app, repo) == 1
        repo.fails_after = None
        assert file(app, repo) == 0
        now = json.dumps([repo.issues, repo.children, repo.labels], sort_keys=True)
        assert (cut, now) == (cut, whole)
    capsys.readouterr()


def test_a_run_that_stops_says_how_far_it_came(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person learns that it's safe to run again."""
    capsys.readouterr()
    repo.fails_after = 7

    assert file(app, repo) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == (
        "",
        "GitHub answered 502: Try later\n"
        "Filed so far: E1 (#1), E1.1 (#2). Run this again to carry on.\n",
    )
    repo.issues.clear()
    repo.fails_after = 0
    file(app, repo)
    assert "Filed so far: nothing new." in capsys.readouterr().err


def test_nothing_is_filed_without_a_yes_to_this_list(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Neither another message nor a list that changed counts."""
    assert file(app, repo, message="msg_other") == 1
    assert not repo.fake.received

    change(app, lambda held: issue(held, "E1.2").update(goal="Something else."))
    write(app)
    repo.hold(app)
    capsys.readouterr()
    assert file(app, repo) == 1
    assert "epic.json changed after the epic yes" in capsys.readouterr().err
    assert not repo.fake.received


def test_nothing_is_filed_before_the_plan_is_on_the_main_branch(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """It could be the wrong repo, and the gate reads the list from there."""
    repo.files["docs/goblin/RISKS.md"] = "0" * 40
    del repo.files["docs/goblin/epic.json"]

    assert file(app, repo) == 1
    assert (
        "The main branch of o/r doesn't hold RISKS.md and epic.json the way they said "
        "yes to it."
    ) in capsys.readouterr().err
    assert not repo.fake.changes()


def test_a_strangers_copy_doesnt_count(app: Path, repo: FakeRepo) -> None:
    """Otherwise anyone could stop an issue from being filed."""
    repo.add("<!-- goblin:E1.2 -->\nMine now.", author_association="NONE")
    repo.add("No hidden line.")
    repo.add("")

    assert file(app, repo) == 0
    assert ids(repo)[3:] == IN_ORDER


def test_new_words_reach_an_open_issue_after_a_new_yes(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A thread would build the old ones otherwise. A closed issue is history."""
    file(app, repo)
    repo.carrying("E1.1")["state"] = "closed"
    old = repo.carrying("E1.1").copy()
    for name in ("E1.1", "E1.2"):
        reword(app, name, goal="Free times show up at once.", title="feat: faster")
    agree(app, repo)
    capsys.readouterr()

    assert file(app, repo) == 0
    assert "brought up to date: E1.2 (#3).\n" in capsys.readouterr().out
    changed = repo.carrying("E1.2")
    assert "## Goal\n\nFree times show up at once.\n" in changed["body"]
    assert changed["title"] == "feat: faster"
    assert repo.carrying("E1.1") == old
    assert file(app, repo) == 0
    assert not repo.fake.changes()


def reword(app: Path, name: str, **words: Any) -> None:
    """Change what one issue says."""
    change(app, lambda held: issue(held, name).update(words))


def test_words_that_somebody_changed_on_github_are_kept(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person decides which ones hold."""
    file(app, repo)
    repo.carrying("E1.2")["body"] += "\n\nNot on Mondays, please."
    reword(app, "E1.2", goal="Something else.")
    agree(app, repo)
    capsys.readouterr()

    assert file(app, repo) == 0
    assert (
        "Changed by hand on GitHub since, so it was left alone: E1.2 (#3)."
    ) in capsys.readouterr().out
    assert not repo.fake.changes()


def test_an_issue_that_left_the_plan_is_named_and_not_closed(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Somebody may be working on it."""
    file(app, repo)
    change(app, lambda held: held["epics"][0]["issues"].pop(1))
    reword(app, "E2.1", after=[])
    agree(app, repo)
    capsys.readouterr()

    assert file(app, repo) == 0
    assert (
        "Still open, and not in the plan anymore: E1.2 (#3)." in capsys.readouterr().out
    )
    assert repo.carrying("E1.2")["state"] == "open"
    repo.carrying("E1.2")["state"] = "closed"
    file(app, repo)
    assert "E1.2" not in capsys.readouterr().out


def add_between(app: Path) -> None:
    """Put a new issue after the first one."""

    def how(held: dict[str, Any]) -> None:
        fresh = issue(held, "E1.2") | {"id": "E1.3", "title": "feat: a new one"}
        held["epics"][0]["issues"].insert(1, fresh)

    change(app, how)


def test_a_new_issue_takes_its_place_in_the_order(app: Path, repo: FakeRepo) -> None:
    """GitHub puts it last, after what the person linked by hand."""
    file(app, repo)
    repo.add("A small one of their own.")
    repo.children[1].append(6)
    add_between(app)
    agree(app, repo)

    assert file(app, repo) == 0
    assert repo.children[1] == [2, 7, 3, 6]


def test_an_order_that_somebody_chose_stays(app: Path, repo: FakeRepo) -> None:
    """Nothing new came, so nothing has to move."""
    file(app, repo)
    repo.children[1].reverse()

    assert file(app, repo) == 0
    assert not repo.fake.changes()


def test_a_repo_without_sub_issues_gets_a_checklist(app: Path, repo: FakeRepo) -> None:
    """Twice is still once."""
    repo.has_sub_issues = False
    file(app, repo)
    assert repo.carrying("E1")["body"].endswith("## Issues\n\n- [ ] #2\n- [ ] #3")

    file(app, repo)
    assert not repo.fake.changes()


def test_it_needs_a_key_and_a_repo_it_can_reach(
    app: Path,
    repo: FakeRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repo out of reach has an exit code of its own."""
    monkeypatch.setattr(repo.fake, "answer", FakeGitHub(repo.fake.url).answer)
    assert file(app, repo) == 3
    assert "Can't reach o/r" in capsys.readouterr().err

    monkeypatch.delenv("GH_TOKEN")
    assert file(app, repo) == 1
    assert capsys.readouterr().err == "No GitHub key. Set GH_TOKEN first.\n"
    assert write(app) == 0


def test_the_plan_is_checked_again_before_filing(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A file can disappear between the yes and the filing."""
    planning(app, "scope.json").unlink()

    assert file(app, repo) == 1
    assert "Nobody chose the sizes yet." in capsys.readouterr().err
    assert not repo.fake.received
