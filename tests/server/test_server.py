"""The server answers over MCP, and says whether it's up."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from starlette.testclient import TestClient

import app_goblin
from app_goblin import server

# The address a host would give it. Nothing here opens a connection.
BASE_URL = "https://goblin.example"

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


def test_lists_one_read_only_tool() -> None:
    """Claude can see that asking changes nothing."""
    (tool,) = ask(lambda client: client.list_tools()).tools

    assert tool.name == "current_version"
    assert tool.description
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.destructive_hint is False
    assert tool.annotations.open_world_hint is False


def test_answers_the_package_version() -> None:
    """The version comes from the package, so a release can't miss it."""
    result = ask(lambda client: client.call_tool("current_version", {}))

    assert not result.is_error
    assert result.structured_content == {"version": app_goblin.__version__}


def test_never_logs_what_a_caller_sent(caplog: pytest.LogCaptureFixture) -> None:
    """A mistyped name could be private, so it isn't kept."""
    caplog.set_level(logging.DEBUG)

    result = ask(lambda client: client.call_tool("my_secret_app", {}))

    assert result.is_error
    assert "my_secret_app" not in caplog.text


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
