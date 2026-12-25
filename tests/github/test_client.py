"""There is one way to send a request, and it never hides a failure."""

import socket
import urllib.request
from unittest.mock import patch

import pytest
from goblin.github.client import Client, GitHubError

from tests.github.fake import Answer, FakeGitHub, running

KEY = "not-a-real-key"


def test_request_sends_the_key_and_reads_json(fake: FakeGitHub) -> None:
    """Every request carries what GitHub asks for."""
    fake.on("GET", "/repos/o/r", Answer(body={"id": 7}))

    assert Client(KEY, fake.url).request("GET", "/repos/o/r") == {"id": 7}

    (request,) = fake.received
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert request.headers["accept"] == "application/vnd.github+json"
    assert request.headers["x-github-api-version"] == "2022-11-28"
    assert request.headers["user-agent"] == "app-goblin"
    assert request.body is None
    assert "content-type" not in request.headers


def test_request_sends_a_body_as_json(fake: FakeGitHub) -> None:
    """Text in any language arrives as it was written."""
    fake.on("POST", "/repos/o/r/labels", Answer(201, {"name": "é"}))

    answer = Client(KEY, fake.url).request("POST", "/repos/o/r/labels", {"name": "é"})

    assert answer == {"name": "é"}
    (request,) = fake.received
    assert request.body == {"name": "é"}
    assert request.headers["content-type"] == "application/json"


def test_the_connection_is_built_once_for_every_request(fake: FakeGitHub) -> None:
    """Building it reads every certificate on the machine, which is slow."""
    fake.on("GET", "/user", Answer())
    client = Client("not-a-real-key", fake.url)
    build = urllib.request.build_opener

    with patch("urllib.request.build_opener", side_effect=build) as built:
        client.request("GET", "/user")
        client.request("GET", "/user")

    assert built.call_count <= 1


def test_an_answer_with_no_content_is_none(fake: FakeGitHub) -> None:
    """GitHub answers some requests with nothing at all."""
    fake.on("DELETE", "/repos/o/r/thing", Answer(204))

    assert Client(KEY, fake.url).request("DELETE", "/repos/o/r/thing") is None


@pytest.mark.parametrize(
    "body, reason",
    [
        ({"message": "Server Error"}, "Server Error"),
        ({"message": "Invalid", "errors": "One reason"}, "Invalid (One reason)"),
        ({"message": "Invalid", "errors": []}, "Invalid"),
        ({"message": None}, "no reason given"),
        (["odd"], "no reason given"),
        ("<html>", "no reason given"),
        (None, "no reason given"),
    ],
)
def test_a_refusal_carries_its_status_and_reason(
    fake: FakeGitHub, body: object, reason: str
) -> None:
    """The caller can tell one refusal from another."""
    fake.on("GET", "/repos/o/r", Answer(500, body))

    with pytest.raises(GitHubError) as caught:
        Client(KEY, fake.url).request("GET", "/repos/o/r")

    assert caught.value.status == 500
    assert caught.value.reason == reason
    assert str(caught.value) == f"GitHub answered 500: {reason}"


def test_an_answer_that_is_not_json_is_a_failure(fake: FakeGitHub) -> None:
    """A half-broken answer is never read as an empty one."""
    fake.on("GET", "/repos/o/r", Answer(200, "<html>"))

    with pytest.raises(GitHubError) as caught:
        Client(KEY, fake.url).request("GET", "/repos/o/r")

    assert str(caught.value) == "GitHub answered 200: not valid JSON"


@pytest.mark.parametrize("status", [200, 500])
def test_an_answer_cut_short_is_a_failure(fake: FakeGitHub, status: int) -> None:
    """Half an answer never passes for a whole one."""
    cut = Answer(status, {"id": 7}, headers={"Content-Length": "999"})
    fake.on("GET", "/repos/o/r", cut)

    with pytest.raises(GitHubError):
        Client(KEY, fake.url).request("GET", "/repos/o/r")


def test_printing_the_client_hides_the_key() -> None:
    """A key in an error report is a leaked key."""
    assert KEY not in repr(Client(KEY))


def test_no_connection_is_a_failure_without_a_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Being offline looks different from being refused."""
    monkeypatch.setenv("no_proxy", "*")
    with socket.socket() as taken:
        # Bound and never listening, so nothing can answer on this port.
        taken.bind(("127.0.0.1", 0))
        client = Client(KEY, f"http://127.0.0.1:{taken.getsockname()[1]}")

        with pytest.raises(GitHubError) as caught:
            client.request("GET", "/repos/o/r")

    assert caught.value.status is None
    assert str(caught.value).startswith("GitHub gave no answer: ")


def test_a_redirect_on_github_keeps_the_key(fake: FakeGitHub) -> None:
    """A renamed repo is still found."""
    fake.on("GET", "/repos/o/old", Answer(301, headers={"Location": "/repositories/7"}))
    fake.on("GET", "/repositories/7", Answer(body={"full_name": "o/new"}))

    answer = Client(KEY, fake.url).request("GET", "/repos/o/old")

    assert answer == {"full_name": "o/new"}
    assert fake.received[1].headers["authorization"] == f"Bearer {KEY}"


def test_a_redirect_elsewhere_never_carries_the_key(fake: FakeGitHub) -> None:
    """GitHub keeps some files on other servers, which must not see the key."""
    with running() as elsewhere:
        elsewhere.on("GET", "/file", Answer(body={"found": True}))
        away = Answer(302, headers={"Location": f"{elsewhere.url}/file"})
        fake.on("GET", "/repos/o/r/file", away)

        answer = Client(KEY, fake.url).request("GET", "/repos/o/r/file")

    assert answer == {"found": True}
    (request,) = elsewhere.received
    assert "authorization" not in request.headers
