"""A security fix that only changes a version merges without the owner's yes."""

import base64
from typing import Any

import merge_gate
import pytest
from goblin.gate import security_update

from tests.gate import test_hostile
from tests.gate.pull import BASE, COMMIT
from tests.gate.test_hostile import CREATED, ask, set_files, set_runs
from tests.gate.test_risk import file
from tests.gate.test_rules import workflow_run
from tests.github.fake import Answer, FakeGitHub

START = "cd" * 20
PYPI = "https://pypi.org/pypi/flask"
UPDATE = {"requirements.txt": ("flask==3.0.0\n", "flask==3.0.1\n")}

honest_pull = test_hostile.honest_pull


def set_change(
    fake: FakeGitHub, files: dict[str, tuple[str, str]], **changes: Any
) -> None:
    """Make the pull request change these files, and close no issue."""
    listed = [file(name, "-old", "+new") for name in files]
    set_files(fake, *listed, **({"body": "A security fix."} | changes))
    compared = {"files": listed, "merge_base_commit": {"sha": START}}
    path = f"/repos/o/r/compare/{BASE}...{COMMIT}"
    fake.on("GET", path, Answer(body=compared))
    for name, texts in files.items():
        for commit, text in zip((START, COMMIT), texts, strict=True):
            held = {"content": base64.b64encode(text.encode()).decode()}
            path = f"/repos/o/r/contents/{name}?ref={commit}"
            fake.on("GET", path, Answer(body=held))


@pytest.fixture(name="update")
def security_fix(honest: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    """Set up a new version of flask that fixes a published warning."""
    files = [{"upload_time_iso_8601": "2020-01-01T00:00:00Z"}]
    pages = {
        f"{PYPI}/3.0.1/json": {"info": {"yanked": False}, "urls": files},
        f"{PYPI}/3.0.0/json": {"vulnerabilities": [{"fixed_in": ["3.0.1"]}]},
    }
    monkeypatch.setattr(
        security_update, "fetch_json", lambda address, _body=None: pages.get(address)
    )
    set_change(honest, UPDATE)
    return honest


def answers(answer: dict[str, Any]) -> list[str]:
    """Return what the six rules said."""
    return [rule["answer"] for rule in answer["rules"]]


def test_a_version_that_fixes_a_warning_needs_no_issue(
    update: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The reason says what it updates, so the person can hear about it."""
    code, answer = ask(update, capsys)

    assert (code, answers(answer)) == (merge_gate.SAFE, ["yes"] * 6)
    said = "It only updates flask 3.0.0 to 3.0.1, which fixes a known warning."
    assert [answer["rules"][place]["reason"] for place in (0, 4)] == [said] * 2


def test_an_update_that_closes_a_bots_issue_goes_ahead(
    update: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A scan filed the warning, and nobody had to approve it."""
    bot = {"login": "github-actions[bot]", "type": "Bot"}
    found = {"state": "open", "user": bot, "body": ""}
    update.on("GET", "/repos/o/r/issues/9", Answer(body=found))
    set_change(update, UPDATE, body="Closes #9")

    code, _ = ask(update, capsys)

    assert code == merge_gate.SAFE


@pytest.mark.parametrize(
    "files",
    [
        UPDATE | {"app/page.py": ("x = 1\n", "x = 2\n")},
        UPDATE | {".github/workflows/ci.yml": ("on: push\n", "on: pull_request\n")},
        {"requirements.txt": ("flask==3.0.0\n", "flask==3.0.1\nredis==5.0.0\n")},
        {"requirements.txt": ("flask==3.0.0\n", "flask==3.0.2\n")},
    ],
    ids=["code too", "a workflow too", "a new package too", "no warning behind it"],
)
def test_an_update_that_does_more_still_waits(
    update: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    files: dict[str, tuple[str, str]],
) -> None:
    """Whatever else it changes, the owner sees it first."""
    set_change(update, files)

    code, answer = ask(update, capsys)

    assert code == merge_gate.NOT_SAFE
    assert answers(answer)[0] == answers(answer)[4] == "no"
    assert "names no issue" in answer["rules"][0]["reason"]


def test_an_update_from_someone_elses_copy_waits(
    update: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A stranger can offer a real fix, and it's still a stranger's."""
    head = {"ref": "fix", "sha": COMMIT, "repo": {"full_name": "stranger/r"}}
    set_change(update, UPDATE, head=head)

    assert answers(ask(update, capsys)[1])[0] == "no"


def test_every_other_rule_still_counts(
    update: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The exception is from asking, and never from testing."""
    set_runs(update, workflow_run(1, "failure", **CREATED))

    code, answer = ask(update, capsys)

    assert code == merge_gate.NOT_SAFE
    assert answers(answer)[:2] == ["yes", "no"]


def test_a_silent_registry_means_wait(
    honest: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The reason says so, because running it again may settle it."""
    set_change(honest, UPDATE)

    code, answer = ask(honest, capsys)

    reason = answer["rules"][0]["reason"]
    assert code == merge_gate.NOT_SAFE
    assert reason.startswith("It names no issue.")
    assert "can't be checked now" in reason


def test_an_answer_it_cannot_read_keeps_the_no(
    update: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """One odd answer can't bring the whole gate down."""
    set_change(update, UPDATE, base={"ref": "main"})

    code, answer = ask(update, capsys)

    assert code == merge_gate.NOT_SAFE
    assert "names no issue" in answer["rules"][0]["reason"]
