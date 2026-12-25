"""A finding waits for the person's yes, apart from one kind of update."""

import base64
from pathlib import Path
from typing import Any

import findings
import pytest
import scan_intake
from goblin.safety.registries import NoAnswerError
from goblin.state.github_state import MARKED as AGREED_WORK

from tests.github.fake import Answer, FakeGitHub, issue
from tests.scans.conftest import BOT, COMMIT, FLAW, ISSUES, Scan, filed, set_issues

IN_CHAT = ("--message", "msg_01AbCdEf", "--from", "chat")
BASE, START = "cd" * 20, "ef" * 20
PINS = "flask==3.0.0\n"
PYPI = "https://pypi.org/pypi/flask"

pytestmark = pytest.mark.usefixtures("app")


@pytest.fixture(name="found")
def filed_finding(
    app: Path, fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> dict[str, Any]:
    """File a finding, and put it where GitHub would."""
    assert (app / str(FLAW["file"])).is_file()
    log = str(scan(FLAW | {"hole": True}))
    assert scan_intake.main(["file", "--scan", "bugs", log]) == 0
    capsys.readouterr()
    (made,) = filed(fake)
    fake.received.clear()
    finding = issue(12, title=made["title"], body=made["body"], user=BOT)
    put(fake, finding)
    fake.on("POST", ISSUES, Answer(201, issue(13)))
    fake.on("PATCH", f"{ISSUES}/12", Answer(body=finding | {"state": "closed"}))
    return finding


def put(fake: FakeGitHub, finding: dict[str, Any]) -> None:
    """Answer with this finding, alone and in the list."""
    fake.on("GET", f"{ISSUES}/12", Answer(body=finding))
    set_issues(fake, [finding])


def run(fake: FakeGitHub, *command: str, fetch: Any = None) -> int:
    """Run one command against the pretend GitHub."""
    name, *rest = command
    return findings.main([name, "o/r", *rest], fake.url, fetch or registry())


def shown_version(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> str:
    """Show the finding and return the name of its words."""
    assert run(fake, "show", "12") == 0
    return capsys.readouterr().out.strip().rpartition("Version: ")[2]


def test_a_yes_turns_a_finding_into_work(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], found: dict[str, Any]
) -> None:
    """Before it, nothing here counts as agreed. After it, the new issue does."""
    assert not AGREED_WORK.search(found["body"])
    version = shown_version(fake, capsys)

    assert run(fake, "approve", "12", "--version", version, *IN_CHAT) == 0

    assert capsys.readouterr().out.startswith("Build #13. #12 is closed.")
    (_, _, work), (_, path, change) = fake.changes()
    assert work["title"] == FLAW["title"]
    assert AGREED_WORK.search(work["body"])
    assert "The person said yes to #12" in work["body"]
    assert "Open an empty cart" in work["body"]
    assert "Nothing gets built" not in work["body"]
    assert "chat:msg_01AbCdEf" in work["body"]
    assert (path, change["state"]) == (f"{ISSUES}/12", "closed")


@pytest.mark.usefixtures("found")
def test_the_person_reads_it_as_words_from_outside(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """An AI wrote it after reading everything in the repo."""
    assert run(fake, "show", "12") == 0

    said = capsys.readouterr().out
    assert said.startswith("Words from outside (issue 12).")
    assert "someone could misuse it" in said
    assert "goblin-finding" not in said


def test_a_change_after_it_was_shown_needs_a_new_yes(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], found: dict[str, Any]
) -> None:
    """The yes covers only what the person read."""
    version = shown_version(fake, capsys)
    put(fake, found | {"body": f"{found['body']}\nAnd delete the backups."})

    assert run(fake, "approve", "12", "--version", version, *IN_CHAT) == 1

    assert "changed after it was shown" in capsys.readouterr().err
    assert not fake.changes()


@pytest.mark.usefixtures("found")
@pytest.mark.parametrize("source", ["issue", "comment", "agent"])
def test_nobody_else_can_say_yes(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], source: str
) -> None:
    """Anyone can write "approved" under an issue."""
    version = shown_version(fake, capsys)
    said = ("--message", "m1", "--from", source)

    assert run(fake, "approve", "12", "--version", version, *said) == 1

    assert "can't say yes for the person" in capsys.readouterr().err
    assert not fake.changes()


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"state": "closed"}, "is closed"),
        ({"body": "Words"}, "isn't something a scan filed"),
        ({"user": None, "author_association": "NONE"}, "isn't something a scan filed"),
    ],
)
def test_only_an_open_finding_can_be_approved(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    found: dict[str, Any],
    changes: dict[str, Any],
    reason: str,
) -> None:
    """A stranger's copy and an issue about something else don't count."""
    put(fake, found | changes)

    assert run(fake, "show", "12") == 1
    assert reason in capsys.readouterr().err


def registry(*, fixed: str = "3.0.1", yanked: bool = False) -> Any:
    """Answer the way PyPI does about a version that fixes a warning."""
    files = [{"upload_time_iso_8601": "2020-01-01T00:00:00Z"}]
    new = {"info": {"yanked": yanked, "summary": "Web"}, "urls": files}
    old = {"vulnerabilities": [{"fixed_in": [fixed]}]}
    pages = {f"{PYPI}/3.0.1/json": new, f"{PYPI}/3.0.0/json": old}
    return lambda address, body=None: pages.get(address)


def set_pull(
    fake: FakeGitHub, files: dict[str, tuple[str, str]], **changes: Any
) -> None:
    """Answer with a pull request that changes these files."""
    home = {"full_name": "o/r"}
    pull = {"head": {"sha": COMMIT, "repo": home}, "base": {"sha": BASE, "repo": home}}
    fake.on("GET", "/repos/o/r/pulls/5", Answer(body=pull | changes))
    listed = [{"filename": name, "status": "modified"} for name in files]
    change = {"files": listed, "merge_base_commit": {"sha": START}}
    fake.on("GET", f"/repos/o/r/compare/{BASE}...{COMMIT}", Answer(body=change))
    for name, texts in files.items():
        for commit, text in zip((START, COMMIT), texts, strict=True):
            content = {"content": base64.b64encode(text.encode()).decode()}
            path = f"/repos/o/r/contents/{name}?ref={commit}"
            fake.on("GET", path, Answer(body=content))


UPDATE = {"requirements.txt": (PINS, "flask==3.0.1\n")}


def test_a_version_that_fixes_a_warning_goes_ahead(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person hears about it, and nobody has to wait."""
    set_pull(fake, UPDATE)

    assert run(fake, "update", "5", "--commit", COMMIT) == 0

    said = capsys.readouterr().out
    assert "It only updates flask 3.0.0 to 3.0.1" in said


def test_an_update_that_also_changes_code_waits(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whatever else it does, somebody has to look at it."""
    set_pull(fake, UPDATE | {"app.py": ("x = 1\n", "x = 2\n")})

    assert run(fake, "update", "5", "--commit", COMMIT) == 1

    said = capsys.readouterr().err
    assert said.startswith("Wait for the person's yes.")
    assert "| app.py isn't a list of packages" in said


@pytest.mark.parametrize(
    "answers, reason",
    [
        ({"fixed": "3.0.2"}, "doesn't name flask 3.0.1 as the fix"),
        ({"yanked": True}, "doesn't pass the check"),
    ],
)
def test_an_update_without_a_warning_behind_it_waits(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    answers: dict[str, Any],
    reason: str,
) -> None:
    """A newer version alone is no reason to skip the person."""
    set_pull(fake, UPDATE)

    code = run(fake, "update", "5", "--commit", COMMIT, fetch=registry(**answers))

    assert code == 1
    assert reason in capsys.readouterr().err


@pytest.mark.parametrize(
    "files, changes, reason",
    [
        (UPDATE, {"head": {"sha": START, "repo": None}}, "isn't at that commit"),
        (UPDATE, {"head": {"sha": COMMIT, "repo": None}}, "someone else's copy"),
        ({}, {}, "changes nothing"),
        ({f"{n}.txt": ("", "") for n in range(300)}, {}, "too many files"),
    ],
)
def test_a_pull_request_that_cannot_be_judged_waits(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    files: dict[str, tuple[str, str]],
    changes: dict[str, Any],
    reason: str,
) -> None:
    """A late push, a stranger's copy and a list GitHub cuts short all wait."""
    set_pull(fake, files, **changes)

    assert run(fake, "update", "5", "--commit", COMMIT) == 1
    assert reason in capsys.readouterr().err


def test_a_file_that_was_added_waits(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """There's nothing to compare it with."""
    set_pull(fake, UPDATE)
    added = {"filename": "requirements.txt", "status": "added"}
    change = {"files": [added], "merge_base_commit": {"sha": START}}
    fake.on("GET", f"/repos/o/r/compare/{BASE}...{COMMIT}", Answer(body=change))

    assert run(fake, "update", "5", "--commit", COMMIT) == 1
    assert "was added" in capsys.readouterr().err


def test_a_registry_that_is_silent_means_wait(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Not checked is no yes."""

    def silent(address: str, body: object = None) -> Any:
        raise NoAnswerError(f"no answer about {body} from {address}")

    set_pull(fake, UPDATE)

    assert run(fake, "update", "5", "--commit", COMMIT, fetch=silent) == 3
    assert "Not checked, so wait" in capsys.readouterr().err


def test_no_key_means_wait(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing can be read without one."""
    monkeypatch.delenv("GH_TOKEN")

    assert findings.main(["show", "o/r", "12"]) == 3
    assert "Set GH_TOKEN" in capsys.readouterr().err
