"""Issues and labels are made once, changed on purpose, and read whole."""

import io
import json
from pathlib import Path
from typing import Any

import github
import pytest

from tests.github.fake import Answer, FakeGitHub, set_pages

ISSUES = "/repos/o/r/issues"
OLDEST_FIRST = "state=all&sort=created&direction=asc&"


@pytest.fixture(name="_key", autouse=True)
def key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the script a key that opens nothing."""
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")


@pytest.fixture(name="text")
def text_file(tmp_path: Path) -> str:
    """Write the text of an issue to a file."""
    path = tmp_path / "body.md"
    path.write_text("Do `this`.\nThen thät.\n", encoding="utf-8")
    return str(path)


def issue(number: int, **changes: Any) -> dict[str, Any]:
    """Make up an issue as GitHub sends it."""
    return {
        "id": 9000 + number,
        "number": number,
        "title": f"Issue {number}",
        "state": "open",
        "body": "Words",
        "labels": [{"name": "Bug", "color": "ff0000"}],
        "html_url": f"https://github.com/o/r/issues/{number}",
        "user": {"login": "someone", "type": "User"},
        "author_association": "OWNER",
    } | changes


def set_issues(fake: FakeGitHub, issues: list[dict[str, Any]]) -> None:
    """Answer with every issue in the repo."""
    set_pages(fake, ISSUES, issues, query=OLDEST_FIRST)


def short(number: int, **changes: Any) -> dict[str, Any]:
    """Return what the script prints about a made-up issue."""
    return {
        "number": number,
        "title": f"Issue {number}",
        "state": "open",
        "labels": ["Bug"],
        "url": f"https://github.com/o/r/issues/{number}",
    } | changes


def run(fake: FakeGitHub, capsys: pytest.CaptureFixture[str], *command: str) -> Any:
    """Run a command that should work, and return its answer."""
    code = github.main(list(command), api=fake.url)
    captured = capsys.readouterr()
    assert (code, captured.err) == (0, "")
    return json.loads(captured.out)


def sent(fake: FakeGitHub) -> list[tuple[str, str, Any]]:
    """Return every request that changes something."""
    return [
        (request.method, request.path, request.body)
        for request in fake.received
        if request.method != "GET"
    ]


def test_create_files_an_issue(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """The text arrives as it was written, backticks and all."""
    fake.on("POST", ISSUES, Answer(201, issue(7)))

    answer = run(
        fake, capsys, "issue", "create", "o/r", "--title", "Fix it",
        "--body-file", text, "--label", "bug", "--label", "p1",
    )  # fmt: skip

    assert answer == short(7, created=True)
    content = {
        "title": "Fix it",
        "body": "Do `this`.\nThen thät.\n",
        "labels": ["bug", "p1"],
    }
    assert sent(fake) == [("POST", ISSUES, content)]


def test_the_same_marker_files_one_issue(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """The second try returns the first one's number."""
    command = ["issue", "create", "o/r", "--title", "Fix it", "--body-file", text]
    command += ["--marker", "E04.3"]
    set_issues(fake, [])
    fake.on("POST", ISSUES, Answer(201, issue(7)))

    first = run(fake, capsys, *command)
    ((_, _, content),) = sent(fake)
    # Someone edits it on GitHub, which changes the line endings, and closes it.
    body = content["body"].replace("\n", "\r\n")
    set_issues(fake, [issue(7, title="New", body=body, state="closed"), issue(8)])
    second = run(fake, capsys, *command)

    assert first == short(7, created=True)
    assert second == short(7, title="New", state="closed", created=False)
    assert content["body"].startswith("<!-- goblin:E04.3 -->\nDo `this`.")
    assert len(sent(fake)) == 1


@pytest.mark.parametrize(
    "other",
    [
        issue(7, body="<!-- goblin:E04.30 -->"),
        issue(7, body="Look for `<!-- goblin:E04.3 -->`"),
        issue(7, body=None),
        issue(7, body="<!-- goblin:E04.3 -->", author_association="NONE"),
        issue(7, body="<!-- goblin:E04.3 -->", author_association="CONTRIBUTOR"),
        issue(7, body="<!-- goblin:E04.3 -->", user=None, author_association="NONE"),
        issue(7, body="<!-- goblin:E04.3 -->", pull_request={}),
    ],
    ids=[
        "longer marker", "marker in a sentence", "no text", "stranger",
        "past contributor", "deleted account", "pull request",
    ],
)  # fmt: skip
def test_only_a_trusted_exact_marker_counts(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    text: str,
    other: dict[str, Any],
) -> None:
    """A stranger can't block an issue by copying its marker first."""
    set_issues(fake, [other])
    fake.on("POST", ISSUES, Answer(201, issue(8)))

    answer = run(
        fake, capsys, "issue", "create", "o/r", "--title", "Fix it",
        "--body-file", text, "--marker", "E04.3",
    )  # fmt: skip

    assert answer["created"] is True


def test_a_marker_left_by_a_bot_counts(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """Workflows file issues too, and GitHub calls their author NONE."""
    bot = {"login": "github-actions[bot]", "type": "Bot"}
    marked = "<!-- goblin:scan -->\nFound"
    found = issue(7, body=marked, user=bot, author_association="NONE")
    set_issues(fake, [found, issue(9, body=marked)])

    answer = run(
        fake, capsys, "issue", "create", "o/r", "--title", "Fix it",
        "--body-file", text, "--marker", "scan",
    )  # fmt: skip

    assert answer == short(7, created=False)
    assert not sent(fake)


def test_nothing_is_filed_when_the_search_fails(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """Half a search can't show that the issue is new."""
    set_issues(fake, [issue(number) for number in range(1, 151)])
    page_two = f"{ISSUES}?{OLDEST_FIRST}per_page=100&page=2"
    fake.on("GET", page_two, Answer(502, {"message": "Bad gateway"}))
    command = ["issue", "create", "o/r", "--title", "Fix it", "--body-file", text]

    assert github.main([*command, "--marker", "E04.3"], api=fake.url) == 1

    assert not sent(fake)
    assert capsys.readouterr().out == ""


def test_read_returns_the_text(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Reading one issue shows who wrote it and what it says."""
    fake.on("GET", f"{ISSUES}/7", Answer(body=issue(7)))

    answer = run(fake, capsys, "issue", "read", "o/r", "7")

    assert answer == short(7, author="someone", body="Words")


def test_read_copes_with_an_empty_issue_by_nobody(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub sends null for no text, and for an account that's gone."""
    fake.on("GET", f"{ISSUES}/7", Answer(body=issue(7, body=None, user=None)))

    answer = run(fake, capsys, "issue", "read", "o/r", "7")

    assert answer == short(7, author=None, body="")


@pytest.mark.parametrize(
    "options, numbers",
    [
        ([], [2, 5]),
        (["--state", "closed"], [3]),
        (["--state", "all"], [2, 3, 5]),
        (["--label", "bug"], [2]),
        (["--label", "BUG", "--label", "p1"], [2]),
        (["--state", "all", "--label", "p1"], [2, 3]),
        (["--label", "none such"], []),
    ],
)
def test_list_filters_by_state_and_label(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    options: list[str],
    numbers: list[int],
) -> None:
    """Pull requests are left out, and numbers come in order."""
    set_issues(
        fake,
        [
            issue(5, labels=[]),
            issue(2, labels=[{"name": "Bug"}, {"name": "p1"}]),
            issue(3, labels=[{"name": "p1"}], state="closed"),
            issue(4, pull_request={}),
        ],
    )

    answer = run(fake, capsys, "issue", "list", "o/r", *options)

    assert [found["number"] for found in answer] == numbers


@pytest.mark.parametrize(
    "options, changes",
    [
        (["--title", "New"], {"title": "New"}),
        (["--add-label", "p1"], {"labels": ["Bug", "p1"]}),
        (["--add-label", "bug"], {"labels": ["bug"]}),
        (["--remove-label", "BUG"], {"labels": []}),
        (["--remove-label", "none such"], {"labels": ["Bug"]}),
        (
            ["--title", "New", "--add-label", "p1", "--remove-label", "bug"],
            {"title": "New", "labels": ["p1"]},
        ),
    ],
)
def test_edit_changes_only_what_was_named(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    options: list[str],
    changes: dict[str, Any],
) -> None:
    """The rest of the issue stays as it is."""
    fake.on("GET", f"{ISSUES}/7", Answer(body=issue(7)))
    fake.on("PATCH", f"{ISSUES}/7", Answer(body=issue(7, title="New")))

    answer = run(fake, capsys, "issue", "edit", "o/r", "7", *options)

    assert answer == short(7, title="New")
    assert sent(fake) == [("PATCH", f"{ISSUES}/7", changes)]


def test_edit_can_empty_the_text(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """An empty file means no text, and not "leave it"."""
    empty = tmp_path / "empty.md"
    empty.touch()
    fake.on("GET", f"{ISSUES}/7", Answer(body=issue(7)))
    fake.on("PATCH", f"{ISSUES}/7", Answer(body=issue(7)))

    run(fake, capsys, "issue", "edit", "o/r", "7", "--body-file", str(empty))

    assert sent(fake) == [("PATCH", f"{ISSUES}/7", {"body": ""})]


@pytest.mark.parametrize(
    "command", [["edit", "o/r", "7", "--title", "x"], ["close", "o/r", "7"]]
)
def test_a_pull_request_is_left_alone(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], command: list[str]
) -> None:
    """Closing issue 7 never closes pull request 7."""
    fake.on("GET", f"{ISSUES}/7", Answer(body=issue(7, pull_request={})))

    assert github.main(["issue", *command], api=fake.url) == 1

    assert capsys.readouterr().err == "#7 is a pull request, not an issue.\n"
    assert not sent(fake)


@pytest.mark.parametrize(
    "options, reason",
    [([], "completed"), (["--reason", "not_planned"], "not_planned")],
)
def test_close_gives_a_reason(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    options: list[str],
    reason: str,
) -> None:
    """GitHub shows done and dropped issues differently."""
    fake.on("GET", f"{ISSUES}/7", Answer(body=issue(7)))
    fake.on("PATCH", f"{ISSUES}/7", Answer(body=issue(7, state="closed")))

    answer = run(fake, capsys, "issue", "close", "o/r", "7", *options)

    assert answer == short(7, state="closed")
    changes = {"state": "closed", "state_reason": reason}
    assert sent(fake) == [("PATCH", f"{ISSUES}/7", changes)]


def test_comment_reads_standard_input(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A dash stands for the text that's piped in."""
    piped = io.TextIOWrapper(io.BytesIO("Dönë.\n".encode()))
    monkeypatch.setattr("sys.stdin", piped)
    url = "https://github.com/o/r/issues/7#issuecomment-5"
    made = Answer(201, {"id": 5, "html_url": url})
    fake.on("POST", f"{ISSUES}/7/comments", made)

    answer = run(fake, capsys, "issue", "comment", "o/r", "7", "--body-file", "-")

    assert answer == {"id": 5, "url": url}
    assert sent(fake) == [("POST", f"{ISSUES}/7/comments", {"body": "Dönë.\n"})]


def test_a_missing_label_is_created_with_its_color(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub refuses a color that starts with #, so it's taken off."""
    label = {"name": "good first", "color": "0e8a16", "description": "Easy"}
    fake.on("POST", "/repos/o/r/labels", Answer(201, label))

    answer = run(
        fake, capsys, "label", "ensure", "o/r", "good first",
        "--color", "#0E8A16", "--description", "Easy",
    )  # fmt: skip

    assert answer == {"name": "good first", "color": "0e8a16", "created": True}
    assert sent(fake) == [("POST", "/repos/o/r/labels", label)]


def test_a_label_that_exists_keeps_its_color(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Someone may have picked that color on purpose."""
    found = Answer(body={"name": "area/a b", "color": "ffffff"})
    fake.on("GET", "/repos/o/r/labels/area%2Fa%20b", found)

    answer = run(
        fake, capsys, "label", "ensure", "o/r", "area/a b", "--color", "0e8a16"
    )

    assert answer == {"name": "area/a b", "color": "ffffff", "created": False}
    assert not sent(fake)


def test_trouble_reading_a_label_never_creates_it(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only a 404 means the label is missing."""
    fake.on("GET", "/repos/o/r/labels/bug", Answer(500, {"message": "Oops"}))
    command = ["label", "ensure", "o/r", "bug", "--color", "0e8a16"]

    assert github.main(command, api=fake.url) == 1

    assert capsys.readouterr().err == "GitHub answered 500: Oops\n"
    assert not sent(fake)


@pytest.mark.parametrize(
    "command",
    [
        ["read", "o/r", "0"],
        ["read", "o/r", "7/comments"],
        ["read", "o", "7"],
        ["edit", "o/r", "7", "--body-file", "/no/such/file"],
        ["create", "o/r", "--title", "x", "--body-file", "BODY", "--marker", "a-->"],
        ["create", "o/r", "--title", "x", "--body-file", "BODY", "--marker", "a--b"],
    ],
)
def test_a_wrong_command_sends_nothing(
    fake: FakeGitHub, text: str, command: list[str]
) -> None:
    """A slip is caught before GitHub hears about it."""
    filled = [text if part == "BODY" else part for part in command]

    with pytest.raises(SystemExit) as caught:
        github.main(["issue", *filled], api=fake.url)

    assert caught.value.code == 2
    assert not fake.received


def test_a_color_is_six_hex_digits(fake: FakeGitHub) -> None:
    """GitHub knows no color names."""
    with pytest.raises(SystemExit) as caught:
        github.main(["label", "ensure", "o/r", "bug", "--color", "red"], api=fake.url)

    assert caught.value.code == 2
    assert not fake.received


def test_a_missing_issue_is_not_a_missing_repo(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub answers 404 to both, so the script asks about the repo too."""
    repo = {"full_name": "o/r", "default_branch": "main", "private": False}
    fake.on("GET", "/repos/o/r", Answer(body=repo))

    assert github.main(["issue", "read", "o/r", "7"], api=fake.url) == 1
    assert capsys.readouterr().err == "GitHub answered 404: Not Found\n"


def test_a_missing_repo_is_named(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every command says so when the whole repo is out of reach."""
    assert github.main(["issue", "read", "o/r", "7"], api=fake.url) == 3
    assert "Can't reach o/r" in capsys.readouterr().err


def test_the_first_failure_stands_when_asking_about_the_repo_fails(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """An outage in between doesn't change what's known."""
    fake.on("GET", "/repos/o/r", Answer(502, {"message": "Bad gateway"}))

    assert github.main(["issue", "read", "o/r", "7"], api=fake.url) == 1
    assert capsys.readouterr().err == "GitHub answered 404: Not Found\n"
