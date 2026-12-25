"""A registry that can't be asked is never read as an empty one."""

import io
import json
import urllib.request
from email.message import Message
from http.client import IncompleteRead
from typing import Any
from urllib.error import HTTPError, URLError

import pytest
from goblin.safety.registries import NoAnswerError, fetch_json

URL = "https://registry.example/tool"


def answer(monkeypatch: pytest.MonkeyPatch, given: object) -> list[Any]:
    """Make every request end this way, and return the requests that are sent."""
    sent: list[Any] = []

    def respond(_: object, request: object, timeout: float) -> io.BytesIO:
        assert timeout > 0
        sent.append(request)
        if isinstance(given, Exception):
            raise given
        assert isinstance(given, bytes)
        return io.BytesIO(given)

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", respond)
    return sent


def refusal(code: int) -> HTTPError:
    """Build a refusal the way urllib raises it."""
    return HTTPError(URL, code, "no", Message(), io.BytesIO(b""))


def test_a_page_comes_back_as_json(monkeypatch: pytest.MonkeyPatch) -> None:
    """A plain question is a GET with no body."""
    sent = answer(monkeypatch, b'{"name": "tool"}')

    assert fetch_json(URL) == {"name": "tool"}
    assert sent[0].full_url == URL
    assert sent[0].get_method() == "GET"
    assert sent[0].get_header("User-agent") == "app-goblin"


def test_a_body_is_sent_as_json(monkeypatch: pytest.MonkeyPatch) -> None:
    """npm's security warnings are asked for with a body."""
    sent = answer(monkeypatch, b"{}")

    assert fetch_json(URL, {"tool": ["1.0.0"]}) == {}
    assert sent[0].get_method() == "POST"
    assert json.loads(sent[0].data) == {"tool": ["1.0.0"]}
    assert sent[0].get_header("Content-type") == "application/json"


def test_a_missing_page_is_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only a plain "not found" means that a package doesn't exist."""
    answer(monkeypatch, refusal(404))

    assert fetch_json(URL) is None


@pytest.mark.parametrize(
    "given, reason",
    [
        (refusal(403), "it answered 403"),
        (refusal(503), "it answered 503"),
        (URLError("no route"), "it gave no answer"),
        (TimeoutError(), "it gave no answer"),
        (IncompleteRead(b""), "it gave no answer"),
        (b"<html>", "its answer can't be read"),
        (b"\xff", "its answer can't be read"),
    ],
    ids=["refused", "down", "no route", "slow", "cut off", "a page", "bytes"],
)
def test_any_other_trouble_is_no_answer(
    monkeypatch: pytest.MonkeyPatch, given: object, reason: str
) -> None:
    """A blocked or broken registry has said nothing about the package."""
    answer(monkeypatch, given)

    with pytest.raises(NoAnswerError, match=reason):
        fetch_json(URL)
