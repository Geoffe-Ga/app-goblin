"""The server answers over MCP, and says whether it's up."""

import asyncio
import itertools
import logging
import re
from collections.abc import Awaitable, Callable, Iterator
from functools import partial
from typing import Any, TypeVar, get_args

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from pydantic import ValidationError
from starlette.requests import Request
from starlette.testclient import TestClient

import app_goblin
from app_goblin import server
from app_goblin.limits import RateLimit
from app_goblin.steps import PlanningFile, State, next_step

# The address a host would give it. Nothing here opens a connection.
BASE_URL = "https://goblin.example"

ASKS_FOR_SUPPORT = (
    r"\b(?:support|sponsor|donat|tips?\b|pay|paid|buy|price|money|coffee)|\$\d"
)

Answer = TypeVar("Answer")


def ask(question: Callable[[Client], Awaitable[Answer]]) -> Answer:
    """Put one question to the server over HTTP, inside this process."""

    async def talk() -> Answer:
        app = server.create_app()
        transport = httpx2.ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=transport, base_url=BASE_URL) as http,
            Client(streamable_http_client(f"{BASE_URL}/mcp", http_client=http)) as mcp,
        ):
            return await question(mcp)

    return asyncio.run(talk())


def test_lists_two_read_only_tools() -> None:
    """Claude can see that asking changes nothing."""
    tools = ask(lambda client: client.list_tools()).tools

    assert {tool.name: tool.title for tool in tools} == {
        "current_version": "Current version",
        "next_step": "Next step",
    }
    for tool in tools:
        # Claude's directory wants what a tool does, and when it's useful.
        assert tool.description
        assert re.fullmatch(r"[^.\n]+\. Useful [^.\n]+\.", tool.description)
        assert tool.input_schema["additionalProperties"] is False
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.annotations.open_world_hint is False


def test_make_tool_still_reaches_the_library() -> None:
    """If only this fails after an mcp update, make_tool is the thing to fix.

    It replaces the library's own model of the arguments, and edits the schema
    that the library publishes.
    """
    tool = server.make_tool(server.current_version, "Current version", "A number.")

    assert tool.description == "A number."
    assert tool.parameters["additionalProperties"] is False
    assert tool.fn_metadata.validate_arguments({}) == {}
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        tool.fn_metadata.validate_arguments({"unknown": 1})


def test_answers_the_package_version() -> None:
    """The version comes from the package, so a release can't miss it."""
    result = ask(lambda client: client.call_tool("current_version", {}))

    assert not result.is_error
    assert result.structured_content == {"version": app_goblin.__version__}


def test_answers_the_next_step() -> None:
    """The answer is a name and a fact."""
    state = {"planning_files": ["IDEA.md"]}
    result = ask(lambda client: client.call_tool("next_step", {"state": state}))

    assert not result.is_error
    assert result.structured_content == {
        "step": "Interview",
        "why": "IDEA.md has no interview answers yet.",
    }


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("my_secret_app", {}),
        ("current_version", {"my_secret_app": 1}),
        ("next_step", {"state": {}, "my_secret_app": 1}),
        ("next_step", {"state": {"my_secret_app": 1}}),
        ("next_step", {"state": {"planning_files": ["my_secret_app"]}}),
    ],
)
def test_refuses_what_it_does_not_know_and_never_logs_it(
    caplog: pytest.LogCaptureFixture, tool: str, arguments: dict[str, Any]
) -> None:
    """A mistake gets an answer, and could be private, so it isn't kept."""
    caplog.set_level(logging.DEBUG)

    result = ask(lambda client: client.call_tool(tool, arguments))

    assert result.is_error
    assert "my_secret_app" not in caplog.text


def test_the_library_logs_errors_only() -> None:
    """This is what keeps callers' words out, whatever the library logs below it."""
    assert logging.getLogger("mcp").level == logging.ERROR


def every_state() -> Iterator[State]:
    """Return each state that an app can be in."""
    names = get_args(PlanningFile)
    choices: dict[str, list[Any]] = {
        "planning_files": [
            some
            for count in range(len(names) + 1)
            for some in itertools.combinations(names, count)
        ],
        "interview_done": [False, True],
        "main_branch": ["missing", "red", "green"],
        "open_pull_request": [False, True],
        "issues": ["none", "open", "closed"],
        "launched": [False, True],
    }
    assert set(choices) == set(State.model_fields)
    for picks in itertools.product(*choices.values()):
        yield State.model_validate(dict(zip(choices, picks, strict=True)))


def test_no_words_from_the_server_ask_for_support_or_money() -> None:
    """Claude's directory bars ads, so the request for support lives elsewhere."""
    listed = ask(lambda client: client.list_tools()).model_dump_json()
    refused = ask(lambda client: client.call_tool("next_step", {})).model_dump_json()
    steps = {next_step(state) for state in every_state()}
    with TestClient(server.create_app(clock=stopped_clock)) as http:
        slowed = [call_with(http, {}) for _ in range(61)][-1]

    # Every step of the path and the last one, so no answer goes unread.
    assert len(steps) == 13
    assert slowed["isError"] is True
    said = f"{listed} {refused} {steps} {slowed}"
    assert re.findall(ASKS_FOR_SUPPORT, said, re.IGNORECASE) == []


@pytest.mark.parametrize(
    "words",
    ["Support App Goblin", "Leave a tip", "Donations welcome", "$5", "a sponsor"],
)
def test_a_request_for_support_would_be_caught(words: str) -> None:
    """The test above would notice one."""
    assert re.search(ASKS_FOR_SUPPORT, words, re.IGNORECASE)


CALL = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {"name": "current_version", "arguments": {}},
}


def call_with(http: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    """Call a tool once, and return the answer as it's sent."""
    response = http.post(
        "/mcp", json=CALL, headers={"accept": "application/json"} | headers
    )
    result: dict[str, Any] = response.json()["result"]
    return result


def stopped_clock() -> float:
    """Keep every call in the same minute."""
    return 0.0


def test_slows_down_one_caller_and_not_another(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The 61st call in a minute gets a clear answer instead of a version."""
    monkeypatch.setenv(server.BEHIND_EDGE, "1")
    with TestClient(server.create_app(clock=stopped_clock)) as http:
        answers = [call_with(http, {"x-real-ip": "192.0.2.1"}) for _ in range(61)]
        neighbor = call_with(http, {"x-real-ip": "192.0.2.2"})

    assert [answer["isError"] for answer in answers] == [False] * 60 + [True]
    assert answers[-1]["content"][0]["text"] == (
        "Slow down: too many calls in a minute. Free in 60 seconds."
    )
    assert neighbor["isError"] is False


@pytest.mark.parametrize("setting", ["", "0"])
def test_a_made_up_address_does_not_lift_the_limit(
    monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    """Without an edge, a caller could write a new address on every call."""
    monkeypatch.setenv(server.BEHIND_EDGE, setting)
    with TestClient(server.create_app(clock=stopped_clock)) as http:
        answers = [
            call_with(http, {"x-real-ip": f"192.0.2.{number}"}) for number in range(61)
        ]

    assert answers[-1]["isError"] is True


def test_people_behind_one_site_each_get_their_own_share(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A site that passes calls along says who asked, so one can't use up the rest."""
    monkeypatch.setenv(server.BEHIND_EDGE, "1")
    site = {"x-real-ip": "198.51.100.1"}
    with TestClient(server.create_app(clock=stopped_clock)) as http:
        flood = [
            call_with(http, site | {server.ASKED_FOR: "192.0.2.1"}) for _ in range(61)
        ]
        neighbor = call_with(http, site | {server.ASKED_FOR: "2001:db8::2"})

    assert [answer["isError"] for answer in flood] == [False] * 60 + [True]
    assert neighbor["isError"] is False


def test_naming_somebody_else_does_not_use_up_their_share(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Anyone can write the header, so a name counts only beside who sent it."""
    monkeypatch.setenv(server.BEHIND_EDGE, "1")
    with TestClient(server.create_app(clock=stopped_clock)) as http:
        for _ in range(61):
            call_with(http, {"x-real-ip": "203.0.113.9", server.ASKED_FOR: "192.0.2.1"})
        through_the_site = call_with(
            http, {"x-real-ip": "198.51.100.1", server.ASKED_FOR: "192.0.2.1"}
        )
        directly = call_with(http, {"x-real-ip": "192.0.2.1"})

    assert through_the_site["isError"] is False
    assert directly["isError"] is False


def test_making_up_callers_runs_into_a_limit_too(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A new name on every call helps only so far."""
    monkeypatch.setenv(server.BEHIND_EDGE, "1")
    with TestClient(server.create_app(clock=stopped_clock)) as http:
        answers = [
            call_with(
                http,
                {
                    "x-real-ip": "203.0.113.9",
                    server.ASKED_FOR: f"192.0.{number // 256}.{number % 256}",
                },
            )
            for number in range(server.PASSED_ALONG_A_MINUTE + 1)
        ]
        neighbor = call_with(http, {"x-real-ip": "192.0.2.2"})

    refused = [answer["isError"] for answer in answers]
    assert refused == [False] * server.PASSED_ALONG_A_MINUTE + [True]
    assert neighbor["isError"] is False


def test_calls_that_were_refused_do_not_use_up_the_sites_share(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One person's flood through the site stops at that person."""
    monkeypatch.setenv(server.BEHIND_EDGE, "1")
    site = {"x-real-ip": "198.51.100.1"}
    with TestClient(server.create_app(clock=stopped_clock)) as http:
        for _ in range(server.PASSED_ALONG_A_MINUTE + 1):
            call_with(http, site | {server.ASKED_FOR: "192.0.2.1"})
        neighbor = call_with(http, site | {server.ASKED_FOR: "192.0.2.2"})

    assert neighbor["isError"] is False


def test_a_flood_of_made_up_people_pushes_nobody_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Past its own limit, a sender can't fill the table of callers."""
    monkeypatch.setenv(server.BEHIND_EDGE, "1")
    monkeypatch.setattr(server, "PASSED_ALONG_A_MINUTE", 3)
    monkeypatch.setattr(server, "RateLimit", partial(RateLimit, max_callers=5))
    with TestClient(server.create_app(clock=stopped_clock)) as http:
        for _ in range(60):
            call_with(http, {"x-real-ip": "192.0.2.1"})
        for number in range(10):
            call_with(
                http,
                {"x-real-ip": "203.0.113.9", server.ASKED_FOR: f"198.51.100.{number}"},
            )
        answer = call_with(http, {"x-real-ip": "192.0.2.1"})

    assert answer["isError"] is True


@pytest.mark.parametrize("name", ["", "someone", "192.0.2.1, 192.0.2.2", "1" * 5000])
def test_a_name_that_is_no_address_counts_as_the_sender(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Only an address is worth keeping in memory."""
    monkeypatch.setenv(server.BEHIND_EDGE, "1")
    with TestClient(server.create_app(clock=stopped_clock)) as http:
        for _ in range(60):
            call_with(http, {"x-real-ip": "203.0.113.9"})
        answer = call_with(http, {"x-real-ip": "203.0.113.9", server.ASKED_FOR: name})

    assert answer["isError"] is True


def test_lets_the_caller_back_in_a_minute_later() -> None:
    """Waiting as long as it said is enough."""
    now = [0.0]
    with TestClient(server.create_app(clock=lambda: now[0])) as http:
        for _ in range(61):
            call_with(http, {})
        now[0] = 59.5
        early = call_with(http, {})
        now[0] = 60.0
        on_time = call_with(http, {})

    assert early["isError"] is True
    assert on_time["isError"] is False


def test_a_missing_header_falls_back_to_the_connection() -> None:
    """Behind an edge that forgot the header, callers still count apart."""
    request = Request({"type": "http", "headers": [], "client": ("192.0.2.7", 1)})

    assert server.caller_of(request, behind_edge=True) == "192.0.2.7"


def test_callers_without_an_address_share_one_count() -> None:
    """Hiding the address doesn't lift the limit."""
    hidden = Request({"type": "http", "headers": []})

    assert server.caller_of(None, behind_edge=True) == "unknown"
    assert server.caller_of(hidden, behind_edge=True) == "unknown"


def test_health_says_it_is_up() -> None:
    """A host can check it without speaking MCP."""
    with TestClient(server.create_app()) as http:
        response = http.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_refuses_an_oversized_request() -> None:
    """A question is tiny, so a huge one is turned away unread."""
    with TestClient(server.create_app()) as http:
        response = http.post(
            "/mcp",
            content=b" " * (server.MAX_REQUEST_BYTES + 1),
            headers={"content-type": "application/json"},
        )

    assert response.status_code == 413
