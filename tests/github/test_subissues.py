"""An epic's issues are linked to it, in order, with or without sub-issues."""

from dataclasses import dataclass, field
from typing import Any

import github
import pytest

from tests.github.fake import Answer, FakeGitHub, Received, issue
from tests.github.script import run

ISSUES = "/repos/o/r/issues"
CHILDREN = f"{ISSUES}/1/sub_issues"
PLAIN_TEXT = "The point.\n\n## Done means\n\n- [ ] It works"


@dataclass
class FakeEpic:
    """Epic 1, whose children GitHub keeps in order."""

    fake: FakeGitHub
    children: list[int]
    newest_first: bool = False

    def __post_init__(self) -> None:
        """Set the answers that never change."""
        self.look = self.fake.answer
        self.fake.on("GET", f"{ISSUES}/1", Answer(body=issue(1, body=PLAIN_TEXT)))
        for number in range(2, 13):
            self.fake.on("GET", f"{ISSUES}/{number}", Answer(body=issue(number)))

    def answer(self, request: Received) -> Answer:
        """Answer the way GitHub does, and remember what changed."""
        found = self.look(request)
        path, _, query = request.path.partition("?")
        if request.method == "GET" and path == CHILDREN:
            first_page = query.endswith("page=1")
            return Answer(body=[issue(n) for n in self.children if first_page])
        if request.method == "POST" and path == CHILDREN:
            place = 0 if self.newest_first else len(self.children)
            self.children.insert(place, request.body["sub_issue_id"] - 9000)
            return Answer(201, issue(1))
        if request.method == "PATCH" and path == f"{CHILDREN}/priority":
            self._move(**{name: id_ - 9000 for name, id_ in request.body.items()})
            return Answer(body=issue(1))
        return found

    def _move(
        self,
        sub_issue_id: int,
        after_id: int | None = None,
        before_id: int | None = None,
    ) -> None:
        """Move one child next to another."""
        self.children.remove(sub_issue_id)
        beside = after_id or before_id or 0
        place = self.children.index(beside) + (1 if after_id else 0)
        self.children.insert(place, sub_issue_id)


@dataclass
class LateEpic(FakeEpic):
    """An epic that somebody else changes, or that GitHub shows too late."""

    # What the epic holds after the first change.
    listed: list[int] = field(default_factory=list)

    def answer(self, request: Received) -> Answer:
        """Swap the children in once one was added."""
        found = super().answer(request)
        if request.method == "POST":
            self.children = self.listed.copy()
        return found


def set_epic(
    fake: FakeGitHub, monkeypatch: pytest.MonkeyPatch, children: list[int], **how: bool
) -> FakeEpic:
    """Run a pretend epic behind the pretend GitHub."""
    epic = FakeEpic(fake, children, **how)
    monkeypatch.setattr(fake, "answer", epic.answer)
    return epic


def numbers(answer: Any) -> list[int]:
    """Return the children's numbers, in the order they came."""
    return [child["number"] for child in answer["children"]]


@pytest.mark.parametrize("newest_first", [False, True])
def test_eight_children_come_back_in_filed_order(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    newest_first: bool,
) -> None:
    """GitHub doesn't promise where a new child goes, so the script checks."""
    epic = set_epic(fake, monkeypatch, [], newest_first=newest_first)
    filed = [str(number) for number in range(2, 10)]

    added = run(fake, capsys, "epic", "add", "o/r", "1", *filed)
    listed = run(fake, capsys, "epic", "list", "o/r", "1")

    assert added == listed
    assert numbers(listed) == epic.children == list(range(2, 10))
    assert listed["epic"] == 1
    assert listed["kept_as"] == "sub-issues"
    assert listed["children"][0] == {
        "number": 2,
        "title": "Issue 2",
        "state": "open",
        "labels": ["Bug"],
        "url": "https://github.com/o/r/issues/2",
    }


def test_linking_a_child_again_changes_nothing(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Running a step twice does no harm, even with a new child beside it."""
    set_epic(fake, monkeypatch, [4, 2, 3])

    again = run(fake, capsys, "epic", "add", "o/r", "1", "2", "4", "2")
    assert numbers(again) == [4, 2, 3]
    assert not fake.changes()

    more = run(fake, capsys, "epic", "add", "o/r", "1", "3", "5", "5")
    assert numbers(more) == [4, 2, 3, 5]
    assert fake.changes() == [("POST", CHILDREN, {"sub_issue_id": 9005})]


def test_a_child_that_somebody_else_adds_goes_last(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two threads can work on one epic, and neither loses an issue."""
    epic = LateEpic(fake, [], listed=[7, 2])
    monkeypatch.setattr(fake, "answer", epic.answer)

    answer = run(fake, capsys, "epic", "add", "o/r", "1", "2")

    assert numbers(answer) == epic.children == [2, 7]


def test_a_child_that_somebody_else_unlinks_stays_out(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Their change stands, and it doesn't stop this one."""
    epic = LateEpic(fake, [3, 4, 5], listed=[2, 3, 5])
    monkeypatch.setattr(fake, "answer", epic.answer)

    answer = run(fake, capsys, "epic", "add", "o/r", "1", "2")

    assert numbers(answer) == epic.children == [3, 5, 2]


def test_a_child_that_github_does_not_show_yet_is_a_failure(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Linking twice is safe, so trying again is the right advice."""
    monkeypatch.setattr(fake, "answer", LateEpic(fake, []).answer)

    assert github.main(["epic", "add", "o/r", "1", "2"], api=fake.url) == 1

    reason = "GitHub doesn't list #2 in epic #1 yet. Run this again.\n"
    assert capsys.readouterr().err == reason


@pytest.mark.parametrize(
    "wanted, moves",
    [
        ([2, 3, 4, 5], 0),
        ([5, 2, 3, 4], 1),
        ([2, 4, 3, 5], 1),
        ([5, 4, 3, 2], 3),
    ],
)
def test_children_can_be_reordered(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    wanted: list[int],
    moves: int,
) -> None:
    """Only what's out of place moves."""
    epic = set_epic(fake, monkeypatch, [2, 3, 4, 5])

    answer = run(fake, capsys, "epic", "order", "o/r", "1", *map(str, wanted))

    assert numbers(answer) == epic.children == wanted
    assert len(fake.changes()) == moves


@pytest.mark.parametrize(
    "wanted, problem",
    [
        (["2", "3"], "Left out: #4."),
        (["2", "3", "4", "9"], "Not in the epic: #9."),
        (["2", "3", "9", "9"], "Left out: #4. Not in the epic: #9. Named twice: #9."),
    ],
)
def test_an_order_names_every_child_once(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    wanted: list[str],
    problem: str,
) -> None:
    """Half an order could hide a child that was added meanwhile."""
    set_epic(fake, monkeypatch, [2, 3, 4])

    assert github.main(["epic", "order", "o/r", "1", *wanted], api=fake.url) == 1

    reason = f"Name each issue of epic #1 once. {problem}\n"
    assert capsys.readouterr().err == reason
    assert not fake.changes()


def test_a_pull_request_is_no_child(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Nothing is linked when one of the numbers is wrong."""
    set_epic(fake, monkeypatch, [])
    fake.on("GET", f"{ISSUES}/3", Answer(body=issue(3, pull_request={})))

    assert github.main(["epic", "add", "o/r", "1", "2", "3"], api=fake.url) == 1

    assert capsys.readouterr().err == "#3 is a pull request, not an issue.\n"
    assert not fake.changes()


def set_plain_epic(fake: FakeGitHub, text: str | None) -> None:
    """Answer without sub-issues, so the epic's text has to do."""
    fake.on("GET", f"{ISSUES}/1", Answer(body=issue(1, body=text)))
    fake.on("PATCH", f"{ISSUES}/1", Answer(body=issue(1)))
    for number in range(2, 7):
        state = "closed" if number == 6 else "open"
        fake.on("GET", f"{ISSUES}/{number}", Answer(body=issue(number, state=state)))


def new_text(fake: FakeGitHub) -> str:
    """Return the text that the epic was given."""
    ((method, path, body),) = fake.changes()
    assert (method, path, list(body)) == ("PATCH", f"{ISSUES}/1", ["body"])
    return str(body["body"])


CHECKLIST = "The point.\n\n- [x] #3\n- [ ] #2 with words\n\nSee #9.\n- [ ] It works"


def test_a_checklist_is_read_where_sub_issues_are_missing(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only lines that are a box and an issue count."""
    set_plain_epic(fake, CHECKLIST)

    answer = run(fake, capsys, "epic", "list", "o/r", "1")

    assert numbers(answer) == [3, 2]
    assert answer["kept_as"] == "checklist"


@pytest.mark.parametrize(
    "text, expected",
    [
        (
            CHECKLIST,
            "The point.\n\n- [x] #3\n- [ ] #2 with words\n- [ ] #4\n- [x] #6\n\n"
            "See #9.\n- [ ] It works",
        ),
        (PLAIN_TEXT, f"{PLAIN_TEXT}\n\n## Issues\n\n- [ ] #4\n- [x] #6"),
        (None, "## Issues\n\n- [ ] #4\n- [x] #6"),
    ],
    ids=["after the last one", "in a new section", "in an empty epic"],
)
def test_children_join_the_checklist(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    text: str | None,
    expected: str,
) -> None:
    """The rest of the epic stays as its author wrote it."""
    set_plain_epic(fake, text)
    named = ["4", "6"] if text != CHECKLIST else ["2", "4", "6"]

    answer = run(fake, capsys, "epic", "add", "o/r", "1", *named)

    assert new_text(fake) == expected
    assert numbers(answer)[-2:] == [4, 6]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("- [ ] #2\n\nEnd.\n", "- [ ] #2\n- [ ] #4\n\nEnd.\n"),
        ("- [ ] #2\n", "- [ ] #2\n- [ ] #4\n"),
        ("Words.\n", "Words.\n\n## Issues\n\n- [ ] #4"),
        ("One.\n\nTwo.", "One.\n\nTwo.\n\n## Issues\n\n- [ ] #4"),
    ],
)
@pytest.mark.parametrize("line_end", ["\n", "\r\n"])
def test_the_text_keeps_its_line_ends(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    text: str,
    expected: str,
    line_end: str,
) -> None:
    """GitHub's web editor ends a line another way than a script does."""
    set_plain_epic(fake, text.replace("\n", line_end))

    run(fake, capsys, "epic", "add", "o/r", "1", "4")

    assert new_text(fake) == expected.replace("\n", line_end)


def test_a_checklist_that_has_them_all_is_left_alone(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """No change means no request."""
    set_plain_epic(fake, CHECKLIST)

    assert numbers(run(fake, capsys, "epic", "add", "o/r", "1", "3")) == [3, 2]
    assert numbers(run(fake, capsys, "epic", "order", "o/r", "1", "3", "2")) == [3, 2]
    assert not fake.changes()


def test_a_checklist_can_be_reordered(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each line keeps its box and its words when it moves."""
    set_plain_epic(fake, f"{CHECKLIST}\n".replace("\n", "\r\n"))

    answer = run(fake, capsys, "epic", "order", "o/r", "1", "2", "3")

    assert numbers(answer) == [2, 3]
    expected = (
        "The point.\n\n- [ ] #2 with words\n- [x] #3\n\nSee #9.\n- [ ] It works\n"
    )
    assert new_text(fake) == expected.replace("\n", "\r\n")


def test_an_issue_listed_twice_keeps_both_lines(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The words beside each of them may matter, so none is dropped."""
    set_plain_epic(fake, "- [ ] #2\n- [ ] #3 one\n- [ ] #3 two")

    run(fake, capsys, "epic", "order", "o/r", "1", "3", "2")

    assert new_text(fake) == "- [ ] #3 one\n- [ ] #3 two\n- [ ] #2"


def test_a_missing_epic_is_not_an_old_github(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Both answer 404, so the epic is read first."""
    repo = {"full_name": "o/r", "default_branch": "main", "private": False}
    fake.on("GET", "/repos/o/r", Answer(body=repo))

    assert github.main(["epic", "list", "o/r", "1"], api=fake.url) == 1
    assert capsys.readouterr().err == "GitHub answered 404: Not Found\n"


def test_trouble_reading_children_is_not_an_old_github(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """An outage must not start a second list in the epic's text."""
    fake.on("GET", f"{ISSUES}/1", Answer(body=issue(1)))
    page = f"{CHILDREN}?per_page=100&page=1"
    fake.on("GET", page, Answer(502, {"message": "Bad gateway"}))

    assert github.main(["epic", "add", "o/r", "1", "2"], api=fake.url) == 1

    assert capsys.readouterr().err == "GitHub answered 502: Bad gateway\n"
    assert not fake.changes()
