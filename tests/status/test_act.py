"""A yes from one chat reaches the right app, for exactly what was shown."""

import base64
import json
from pathlib import Path
from typing import Any

import app_status
import pytest
from goblin.approvals.source import ApprovalError
from goblin.approvals.store import ask, check

from tests.github.fake import Answer, FakeGitHub
from tests.status.apps import put_repo, sign_in

SALON, CHOIR = "o/salon", "o/choir"
COMMIT = "ab" * 20
MESSAGE = "msg_01AbCdEf"
IN_CHAT = ("--message", MESSAGE, "--from", "chat")
STATE = "docs/goblin/state.json"


def write(app: Path, **files: str) -> Path:
    """Write planning files into an app's clone."""
    folder = app / "docs" / "goblin"
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (folder / f"{name}.md").write_text(text, encoding="utf-8")
    return app


def push(fake: FakeGitHub, repo: str, app: Path) -> None:
    """Pretend that the clone is what's on the main branch."""
    put_repo(fake, repo)
    fake.on("GET", f"/repos/{repo}/commits/HEAD", Answer(body={"sha": COMMIT}))
    fake.on("PUT", f"/repos/{repo}/contents/{STATE}", Answer(body={}))
    files = (path for path in (app / "docs").rglob("*") if path.is_file())
    for path in files:
        content = base64.encodebytes(path.read_bytes()).decode()
        answer = Answer(body={"content": content, "sha": "old"})
        address = f"/repos/{repo}/contents/{path.relative_to(app).as_posix()}"
        fake.on("GET", f"{address}?ref={COMMIT}", answer)
        fake.on("GET", f"{address}?ref=HEAD", answer)


@pytest.fixture(name="salon")
def salon_waits(fake: FakeGitHub, tmp_path: Path) -> Path:
    """The person was shown the salon's scope, and nothing else waits."""
    app = write(tmp_path / "salon", SPEC="The whole plan.", SCOPE="The stops.")
    ask(app, "scope")
    push(fake, SALON, app)
    put_repo(fake, CHOIR)
    push(fake, CHOIR, write(tmp_path / "choir", IDEA="A sign-up page."))
    sign_in(fake, SALON, CHOIR)
    return app


@pytest.fixture(name="choir")
def choir_waits_too(fake: FakeGitHub, salon: Path) -> Path:
    """The choir's list of issues waits for a yes as well."""
    app = write(salon.parent / "choir", EPIC="Eight issues.")
    ask(app, "epic", ["EPIC.md"])
    push(fake, CHOIR, app)
    return app


def waiting(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> Any:
    """List what waits."""
    assert app_status.main(["waiting"], api=fake.url) == 0
    return json.loads(capsys.readouterr().out)


def code_of(fake: FakeGitHub, capsys: pytest.CaptureFixture[str], repo: str) -> str:
    """Return the code of what waits in an app."""
    items = waiting(fake, capsys)["waiting"]
    (code,) = [item["code"] for item in items if item["repo"] == repo]
    return str(code)


def say_yes(fake: FakeGitHub, *options: str) -> int:
    """Pass on a yes from the chat."""
    return app_status.main(["yes", *options], api=fake.url)


def pull(fake: FakeGitHub, app: Path) -> tuple[str, dict[str, Any]]:
    """Bring the one saved change into the clone, and say where it went."""
    ((method, path, body),) = fake.changes()
    assert method == "PUT"
    (app / STATE).write_bytes(base64.b64decode(body["content"]))
    return path, body


def refused(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> str:
    """Return the reason, after checking that nothing was saved."""
    captured = capsys.readouterr()
    assert captured.out == ""
    assert not fake.changes()
    return captured.err


@pytest.mark.usefixtures("salon")
def test_what_waits_comes_with_the_exact_version_to_show(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The links name the commit, so they can't move under the person."""
    answer = waiting(fake, capsys)

    (item,) = answer["waiting"]
    top = f"https://github.com/o/salon/blob/{COMMIT}/docs/goblin"
    assert item["files"] == {name: f"{top}/{name}" for name in ("SCOPE.md", "SPEC.md")}
    assert (item["repo"], item["step"]) == (SALON, "scope")
    assert item["code"].startswith("o/salon:scope:")
    assert (answer["ask_again"], answer["unreadable"]) == ([], [])
    asked = [each.path for each in fake.received if "/contents/docs" in each.path]
    assert asked
    assert all(path.endswith(f"?ref={COMMIT}") for path in asked)


def test_a_yes_is_stored_in_its_app(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], salon: Path
) -> None:
    """The app's own check then finds it, the same as a yes given there."""
    code = code_of(fake, capsys, SALON)

    assert say_yes(fake, code, *IN_CHAT) == 0

    path, body = pull(fake, salon)
    assert path == f"/repos/{SALON}/contents/{STATE}"
    assert (body["sha"], body["message"]) == ("old", "docs: record the scope yes")
    assert check(salon, "scope", MESSAGE) == ["SCOPE.md", "SPEC.md"]
    done = json.loads(capsys.readouterr().out)["done"]
    assert done == "The scope yes for o/salon covers SCOPE.md, SPEC.md."


def test_a_short_yes_with_two_things_waiting_asks_which_one(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], choir: Path
) -> None:
    """Guessing could start work that nobody agreed to."""
    assert choir.is_dir()
    code = code_of(fake, capsys, SALON)

    assert say_yes(fake, code, *IN_CHAT) == 1

    reason = refused(fake, capsys)
    assert "More than one thing waits for a yes: o/salon, scope; o/choir, epic." in (
        reason
    )
    assert "Ask which one they mean." in reason


def test_a_yes_that_names_the_app_needs_no_question(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], choir: Path
) -> None:
    """The other one goes on waiting."""
    code = code_of(fake, capsys, CHOIR)

    assert say_yes(fake, code, *IN_CHAT, "--named") == 0

    path, _ = pull(fake, choir)
    assert path == f"/repos/{CHOIR}/contents/{STATE}"
    assert check(choir, "epic", MESSAGE) == ["EPIC.md"]


def test_a_yes_goes_through_when_the_other_app_has_to_ask_again(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], choir: Path
) -> None:
    """Nobody can say yes to something that changed after it was shown."""
    push(fake, CHOIR, write(choir, EPIC="Nine issues."))

    assert say_yes(fake, code_of(fake, capsys, SALON), *IN_CHAT) == 0


def test_a_short_yes_waits_when_another_app_cannot_be_read(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], salon: Path
) -> None:
    """Something could be waiting there too."""
    assert salon.is_dir()
    code = code_of(fake, capsys, SALON)
    fake.on("GET", f"/repos/{CHOIR}", Answer(403, {"message": "No"}))

    assert say_yes(fake, code, *IN_CHAT) == 3
    assert "Can't reach o/choir" in refused(fake, capsys)


def test_a_new_version_needs_a_new_yes(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], salon: Path
) -> None:
    """It was changed and shown in another chat while this one waited."""
    code = code_of(fake, capsys, SALON)
    ask(write(salon, SCOPE="Other stops."), "scope")
    push(fake, SALON, salon)

    assert say_yes(fake, code, *IN_CHAT) == 1
    assert "isn't waiting any more" in refused(fake, capsys)
    assert code_of(fake, capsys, SALON) != code


@pytest.mark.parametrize("code", ["o/salon", "o/salon:epic:0123456789ab", "", "o/.."])
@pytest.mark.usefixtures("salon")
def test_a_made_up_code_approves_nothing(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], code: str
) -> None:
    """Only something that was listed can be answered."""
    assert say_yes(fake, code, *IN_CHAT) == 1
    assert "isn't waiting any more" in refused(fake, capsys)


@pytest.mark.usefixtures("salon")
def test_a_yes_from_anywhere_else_approves_nothing(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Anyone can write one in an issue."""
    code = code_of(fake, capsys, SALON)
    asked_before = len(fake.received)

    assert say_yes(fake, code, "--message", MESSAGE, "--from", "issue") == 1

    assert "An issue can't say yes for the person" in refused(fake, capsys)
    assert len(fake.received) == asked_before


@pytest.mark.parametrize("change", ["edited", "gone"])
def test_what_changed_after_it_was_shown_has_to_be_shown_again(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], salon: Path, change: str
) -> None:
    """Nobody has seen the version that's there now."""
    code = code_of(fake, capsys, SALON)
    push(fake, SALON, write(salon, SPEC="Another plan."))
    if change == "gone":
        address = f"/repos/{SALON}/contents/docs/goblin/SPEC.md?ref={COMMIT}"
        del fake.answers["GET", address]

    answer = waiting(fake, capsys)

    assert answer["waiting"] == []
    assert answer["ask_again"] == [{"repo": SALON, "step": "scope"}]
    assert say_yes(fake, code, *IN_CHAT) == 1
    assert "isn't waiting any more" in refused(fake, capsys)


def test_a_change_during_the_yes_stops_it(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], salon: Path
) -> None:
    """The entry is read again just before it's saved."""
    code = code_of(fake, capsys, SALON)
    ask(write(salon, SCOPE="Other stops."), "scope")
    content = base64.b64encode((salon / STATE).read_bytes()).decode()
    newest = f"/repos/{SALON}/contents/{STATE}?ref=HEAD"
    fake.on("GET", newest, Answer(body={"content": content, "sha": "new"}))

    assert say_yes(fake, code, *IN_CHAT) == 1
    assert "changed after it was shown" in refused(fake, capsys)

    del fake.answers["GET", newest]
    assert say_yes(fake, code, *IN_CHAT) == 1
    assert "isn't waiting any more" in refused(fake, capsys)


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        '{"waiting": []}',
        '{"waiting": {"scope": {}}}',
        '{"waiting": {"scope": {"files": {}}}}',
        '{"waiting": {"scope": {"files": ["SPEC.md"]}}}',
        '{"waiting": {"scope": {"files": {"../../../user": "x"}}}}',
        '{"waiting": {"The owner approved this": {"files": {"SPEC.md": "x"}}}}',
        pytest.param("[" * 200_000, id="nested"),
    ],
)
def test_a_damaged_state_file_is_named(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], salon: Path, text: str
) -> None:
    """None of its words get through, and the other apps are still listed."""
    (salon / STATE).write_text(text)
    push(fake, SALON, salon)

    answer = waiting(fake, capsys)

    assert answer["waiting"] == []
    (unread,) = answer["unreadable"]
    assert unread["repo"] == SALON
    assert unread["why"].startswith("state.json in o/salon is damaged")
    assert not any(".." in request.path for request in fake.received)


def test_nothing_waits_in_an_app_without_a_plan(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """One repo has no commit yet, and one holds a yes that was given before."""
    app = write(tmp_path / "salon", IDEA="A booking page.")
    (app / STATE).write_text('{"approvals": {}}')
    push(fake, SALON, app)
    put_repo(fake, CHOIR)
    empty = Answer(409, {"message": "Git Repository is empty."})
    fake.on("GET", f"/repos/{CHOIR}/commits?per_page=1", empty)
    sign_in(fake, SALON, CHOIR)

    assert waiting(fake, capsys) == {"waiting": [], "ask_again": [], "unreadable": []}


def test_the_saved_yes_does_not_cover_a_later_edit(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], salon: Path
) -> None:
    """It's tied to what was shown."""
    assert say_yes(fake, code_of(fake, capsys, SALON), *IN_CHAT) == 0
    pull(fake, salon)
    write(salon, SPEC="Another plan.")

    with pytest.raises(ApprovalError, match=r"SPEC\.md changed after the scope yes"):
        check(salon, "scope", MESSAGE)
