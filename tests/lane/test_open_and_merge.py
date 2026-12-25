"""One issue goes from a branch to the main branch, and only through the gate."""

from pathlib import Path
from typing import Any

import lane
import pytest
from goblin.gate.decide import decide
from goblin.github.client import Client

from tests.lane.conftest import Ask
from tests.lane.fake_app import FakeApp
from tests.lane.test_step import NOT_THE_LANES, PAUSE

TEXT = """\
**What changed for you:** The button is blue.

**Why:** Nobody saw it.

**How to undo it:** Revert this pull request.

Closes #2
"""


@pytest.fixture(name="text")
def make_text(tmp_path: Path) -> Path:
    """Write what the pull request says."""
    path = tmp_path / "text.md"
    path.write_text(TEXT, encoding="utf-8")
    return path


def options(text: Path, issue: int = 2) -> list[object]:
    """Return what the skill gives to open one."""
    return [issue, "--title", "Blue", "--body-file", text]


def test_an_issue_goes_from_open_to_merged(
    filed: FakeApp, run: Ask, text: Path
) -> None:
    """The script can name every step on the way."""
    steps = [run("step")["step"]]
    opened = run("open", *options(text))
    steps.append(run("step")["step"])
    filed.pulls[0].pass_checks("CHANGES_REQUESTED")
    steps.append(run("step")["step"])
    filed.pulls[0].commit = "ef" * 20
    filed.pulls[0].pass_checks()
    steps.append(run("step")["step"])
    merged = run("merge", opened["number"])

    assert steps == ["build", "wait", "fix", "merge"]
    assert (opened["created"], opened["base"], opened["draft"]) == (True, "main", False)
    assert (merged["merged"], merged["reviewed"]) == (True, "ef" * 20)
    assert filed.issues[1]["state"] == "closed"
    assert run("step")["issue"] == 3


def test_opening_again_gives_the_same_one(filed: FakeApp, run: Ask, text: Path) -> None:
    """A thread that stopped halfway can run the same command."""
    first = run("open", *options(text))

    assert run("open", *options(text)) == first | {"created": False}
    assert len(filed.pulls) == 1


@pytest.mark.parametrize(
    "old, new, words",
    [
        ("Closes #2", "", 'Write "Closes #2"'),
        ("Closes #2", "Closes #2 and fixes #3", "name no other issue"),
        ("Closes #2", "`Closes #2`", 'Write "Closes #2"'),
        ("Nobody saw it.", "", "**Why:**"),
    ],
)
def test_a_text_that_leaves_something_out_opens_nothing(
    filed: FakeApp, run: Ask, text: Path, old: str, new: str, words: str
) -> None:
    """The person reads it later, and the gate goes by the issue it names."""
    text.write_text(TEXT.replace(old, new), encoding="utf-8")

    assert words in run("open", *options(text), code=4)
    assert not filed.pulls


@pytest.mark.parametrize(
    "issue, words",
    [
        (1, "isn't an open issue"),
        (3, "It waits for #2"),
        (6, "isn't an open issue"),
        (9, "isn't an open issue"),
    ],
)
def test_an_issue_that_cant_be_built_opens_nothing(
    filed: FakeApp, run: Ask, text: Path, issue: int, words: str
) -> None:
    """An epic, one that waits, a stranger's and one that isn't there."""
    filed.add("Please add this.", author_association="NONE")
    text.write_text(TEXT.replace("#2", f"#{issue}"), encoding="utf-8")

    assert words in run("open", *options(text, issue), code=4)
    assert not filed.pulls


def test_a_paused_app_opens_nothing(filed: FakeApp, run: Ask, text: Path) -> None:
    """The person stopped it, and the branch keeps the work."""
    filed.add(**PAUSE)

    assert "The app is paused" in run("open", *options(text), code=4)
    assert not filed.fake.changes()


def test_a_second_one_isnt_opened(filed: FakeApp, run: Ask, text: Path) -> None:
    """The first is named, so the thread knows what to finish."""
    filed.pull(3)

    said = run("open", *options(text), code=4)

    assert "Pull request #101 is open and builds #3." in said
    assert not filed.fake.changes()


@pytest.mark.parametrize("changes", NOT_THE_LANES)
def test_one_that_isnt_the_lanes_stops_nothing(
    filed: FakeApp, run: Ask, text: Path, changes: dict[str, Any]
) -> None:
    """A parked one doesn't count, and a stranger can't hold up the app."""
    filed.pull(3, **changes)

    assert run("open", *options(text))["number"] == 102


def test_the_next_one_opens_after_the_merge(
    filed: FakeApp, run: Ask, text: Path
) -> None:
    """One at a time is still all of them."""
    run("open", *options(text))
    filed.pulls[0].pass_checks()
    run("merge", 101)
    text.write_text(TEXT.replace("#2", "#3"), encoding="utf-8")

    assert run("open", *options(text, 3))["number"] == 102


@pytest.mark.parametrize(
    "review, words",
    [
        (None, "has no review yet"),
        ("CHANGES_REQUESTED", "asks for changes"),
        ("broken", "left no verdict"),
    ],
)
def test_the_gates_no_is_final(
    filed: FakeApp, run: Ask, review: str | None, words: str
) -> None:
    """It says every reason, and nothing changes on GitHub."""
    pull = filed.pull(2)
    pull.pass_checks(review)

    said = run("merge", 101, code=4)

    assert said.startswith("Not merged.")
    assert words in said
    assert not filed.fake.changes()


def test_a_risky_change_isnt_merged(filed: FakeApp, run: Ask) -> None:
    """Its suggestions aren't filed either, because the next push gets new ones."""
    pull = filed.pull(2)
    pull.pass_checks("COMMENTS")
    pull.patch = "+price = 0"

    assert "payments" in run("merge", 101, code=4)
    assert not filed.fake.changes()


def test_what_the_review_suggests_is_filed_before_the_merge(
    filed: FakeApp, run: Ask
) -> None:
    """It gets an issue of its own, outside the epic."""
    filed.pull(2).pass_checks("COMMENTS")

    merged = run("merge", 101)

    assert (merged["merged"], merged["filed"]) == (True, [6])
    assert filed.issues[5]["title"].startswith("Follow up on #101")
    assert 6 not in filed.children[1]


def test_a_push_during_the_merge_stops_it(
    filed: FakeApp, run: Ask, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The gate judged another commit. What the review suggested stays filed."""
    pull = filed.pull(2)
    pull.pass_checks("COMMENTS")

    def decide_then_push(
        client: Client, repo: str, number: int, **given: Any
    ) -> dict[str, Any]:
        """Let somebody push right after the gate's yes."""
        answer = decide(client, repo, number, **given)
        if len(filed.issues) > 5:
            pull.commit = "ef" * 20
        return answer

    monkeypatch.setattr("goblin.lane.pulls.decide", decide_then_push)

    assert "is now at commit" in run("merge", 101, code=1)
    assert filed.issues[1]["state"] == "open"
    assert filed.issues[5]["title"].startswith("Follow up on #101")


def test_it_says_what_it_couldnt_read(
    filed: FakeApp,
    run: Ask,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No key and no access are told apart."""
    assert lane.main(["step", "x/y"], api=filed.fake.url) == 3
    assert "Can't reach x/y" in capsys.readouterr().err

    monkeypatch.delenv("GH_TOKEN")
    assert run("step", code=1) == "No GitHub key. Set GH_TOKEN first.\n"
