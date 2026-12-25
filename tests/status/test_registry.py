"""The list of apps is private, complete and never written over by mistake."""

import base64
import json
from typing import Any

import app_status
import pytest
from goblin.github.client import Client, GitHubError
from goblin.status.registry import ListOutOfReachError, read_apps

from tests.github.fake import Answer, FakeGitHub, Received

HOME = "/repos/o/app-goblin-apps"
FILE = f"{HOME}/contents/apps.json"
BLOCKED = Answer(403, {"message": "Not enabled for this session"})


def put_repo(fake: FakeGitHub, repo: str, *, private: bool = True) -> None:
    """Pretend that a repo is there. GitHub finds it by a name in small letters too."""
    address = f"/repos/{repo.lower()}"
    facts = {"full_name": repo, "default_branch": "main", "private": private}
    fake.on("GET", address, Answer(body=facts))
    fake.on("GET", f"{address}/commits?per_page=1", Answer(body=[{"sha": "ab"}]))


def put_list(fake: FakeGitHub, text: str) -> None:
    """Pretend that the list of apps holds this text."""
    # GitHub breaks long text into lines, as this does.
    content = base64.encodebytes(text.encode()).decode()
    fake.on("GET", FILE, Answer(body={"content": content, "sha": "old"}))


@pytest.fixture(name="github")
def github_with_an_app(fake: FakeGitHub) -> FakeGitHub:
    """The person has one app and a private repo for the list."""
    fake.on("GET", "/user", Answer(body={"login": "o"}))
    put_repo(fake, "o/Salon")
    put_repo(fake, "o/app-goblin-apps")
    fake.on("PUT", FILE, Answer(201, {}))
    return fake


def add(fake: FakeGitHub, capsys: pytest.CaptureFixture[str], app: str) -> Any:
    """Add an app, and return the answer."""
    assert app_status.main(["add", app], api=fake.url) == 0
    return json.loads(capsys.readouterr().out)


def refuse(fake: FakeGitHub, capsys: pytest.CaptureFixture[str], code: int) -> str:
    """Try to add an app where that can't work, and return what the script says."""
    assert app_status.main(["add", "o/salon"], api=fake.url) == code
    captured = capsys.readouterr()
    assert captured.out == ""
    return captured.err


def written(change: tuple[str, str, Any]) -> Any:
    """Return the list that a request saves."""
    return json.loads(base64.b64decode(change[2]["content"]))


def reveal_when_made(fake: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hide the repo for the list until something asks GitHub to make it."""
    there = fake.answers.pop(("GET", HOME))
    fake.on("POST", "/user/repos", Answer(201, {"private": True}))
    look_up = fake.answer

    def answer(request: Received) -> Answer:
        if request.method == "POST":
            fake.on("GET", HOME, there)
        return look_up(request)

    monkeypatch.setattr(fake, "answer", answer)


def test_the_first_app_makes_a_private_repo_for_the_list(
    github: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Nobody else should see which apps a person has."""
    reveal_when_made(github, monkeypatch)

    assert add(github, capsys, "o/salon") == {
        "app": "o/Salon",
        "list": "o/app-goblin-apps",
        "added": True,
    }

    make, save = github.changes()
    assert make[:2] == ("POST", "/user/repos")
    assert (make[2]["name"], make[2]["private"]) == ("app-goblin-apps", True)
    assert save[:2] == ("PUT", FILE)
    assert "sha" not in save[2]
    assert written(save) == {"apps": [{"repo": "o/Salon"}]}


def test_a_new_app_joins_the_ones_on_the_list(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """What the list says about the others stays as it is."""
    bakery = {"repo": "o/bakery", "kept": "as it was"}
    put_list(github, json.dumps({"apps": [bakery]}))

    assert add(github, capsys, "o/salon")["added"] is True

    (save,) = github.changes()
    assert save[2]["message"] == "Add o/Salon"
    assert save[2]["sha"] == "old"
    assert written(save) == {"apps": [bakery, {"repo": "o/Salon"}]}


@pytest.mark.parametrize("listed", ["o/Salon", "O/salon"])
def test_adding_an_app_twice_changes_nothing(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str], listed: str
) -> None:
    """GitHub reads capitals and small letters as the same name."""
    put_list(github, json.dumps({"apps": [{"repo": listed}]}))

    assert add(github, capsys, "o/salon")["added"] is False
    assert not github.changes()


def test_a_public_repo_never_gets_the_list(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person may have made it public by mistake."""
    put_repo(github, "o/app-goblin-apps", private=False)

    assert "o/app-goblin-apps is public" in refuse(github, capsys, 1)
    assert not github.changes()


@pytest.mark.parametrize(
    "made",
    [
        Answer(201, {"private": True}),
        Answer(422, {"message": "name already exists on this account"}),
    ],
    ids=["made just now", "made before"],
)
def test_a_list_this_session_cannot_open_is_not_a_missing_one(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str], made: Answer
) -> None:
    """Duet says no to any repo it wasn't given, whether it's there or not."""
    github.on("GET", HOME, BLOCKED)
    github.on("POST", "/user/repos", made)

    assert "give this session access to it" in refuse(github, capsys, 3)
    assert [change[0] for change in github.changes()] == ["POST"]


def test_a_key_that_cannot_make_a_repo_says_so(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub's own reason helps more than a guess."""
    del github.answers["GET", HOME]
    github.on("POST", "/user/repos", Answer(403, {"message": "Not by this key"}))

    assert "403: Not by this key" in refuse(github, capsys, 1)


def test_an_app_out_of_reach_makes_no_list(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The name is probably wrong, so nothing should come of it."""
    github.on("GET", "/repos/o/salon", BLOCKED)
    del github.answers["GET", HOME]

    assert "Can't reach o/salon" in refuse(github, capsys, 3)
    assert not github.changes()


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{",
        "[]",
        "{}",
        '{"apps": "o/salon"}',
        '{"apps": {}}',
        '{"apps": ["o/salon"]}',
        '{"apps": [{"repo": null}]}',
        '{"apps": [{"repo": "o/salon/../../user"}]}',
        pytest.param("[" * 200_000, id="nested"),
    ],
)
def test_a_damaged_list_is_never_written_over(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """Starting again would lose every app that was on it."""
    put_list(github, text)

    assert "is damaged" in refuse(github, capsys, 1)
    assert not github.changes()


def test_a_change_made_meanwhile_is_not_lost(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub compares versions, and the person hears that nothing was saved."""
    put_list(github, '{"apps": []}')
    github.on("PUT", FILE, Answer(409, {"message": "apps.json does not match"}))

    assert "409: apps.json does not match" in refuse(github, capsys, 1)


def test_the_list_names_every_app(github: FakeGitHub) -> None:
    """In the order they were added."""
    put_list(github, '{"apps": [{"repo": "o/salon"}, {"repo": "o/bakery"}]}')

    assert read_apps(Client("k", github.url)) == ["o/salon", "o/bakery"]


def test_a_repo_without_the_file_lists_no_apps(github: FakeGitHub) -> None:
    """It was made, and nothing was saved in it yet."""
    assert not read_apps(Client("k", github.url))


def test_a_list_that_cannot_be_read_is_never_an_empty_one(github: FakeGitHub) -> None:
    """No apps and no answer aren't the same thing."""
    client = Client("k", github.url)
    github.on("GET", FILE, Answer(502, {"message": "Bad"}))
    with pytest.raises(GitHubError, match="502: Bad"):
        read_apps(client)

    github.on("GET", HOME, BLOCKED)
    with pytest.raises(ListOutOfReachError, match="o/app-goblin-apps"):
        read_apps(client)


def test_the_script_needs_a_key(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without one, GitHub would answer as if every app were missing."""
    monkeypatch.delenv("GH_TOKEN")

    assert "No GitHub key" in refuse(fake, capsys, 1)
    assert not fake.received
