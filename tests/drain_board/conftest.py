"""A board with a pretend sign-in, a clock that stands still, and made-up repos."""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from drain_board.app import PATH, make_app
from drain_board.grants import READ, REPOS, WRITE, Grant, RefusedError
from drain_board.store import Store

NOW = datetime(2026, 1, 15, 20, 7, tzinfo=UTC)
HOUR = int(NOW.timestamp()) // 3600
ZONE = "America/Los_Angeles"
PEOPLE = {
    # What the page's sign-in may do, what an assistant may do, and a second person.
    "Bearer oat_page": Grant("one", frozenset({READ, REPOS}), ZONE),
    "Bearer oat_duet": Grant("one", frozenset({READ, WRITE}), ZONE),
    "Bearer oat_other": Grant("two", frozenset({READ, WRITE, REPOS}), ZONE),
    "Bearer oat_nothing": Grant("three", frozenset(), ZONE),
}
Call = Callable[..., Any]


def authorize(bearer: str) -> Grant:
    """Know the people above, and nobody else."""
    if bearer not in PEOPLE:
        raise RefusedError(401)
    return PEOPLE[bearer]


@pytest.fixture
def file(tmp_path: Path) -> Path:
    """Where the board keeps everything."""
    return tmp_path / "drains.sqlite"


@pytest.fixture
def store(file: Path) -> Store:
    """An empty board."""
    return Store(file)


@pytest.fixture
def web(store: Store) -> TestClient:
    """The service, with nothing on any list."""
    return TestClient(make_app(store, authorize, lambda: NOW))


@pytest.fixture
def rpc(web: TestClient) -> Call:
    """Send one JSON-RPC request as somebody."""

    def send(
        method: str, params: dict[str, Any] | None = None, who: str = "duet"
    ) -> Any:
        return web.post(
            PATH,
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
            headers={"Authorization": f"Bearer oat_{who}"},
        )

    return send


@pytest.fixture
def tool(rpc: Call) -> Call:
    """Call one tool as somebody, and give back its result."""

    def call(name: str, who: str = "duet", **sent: Any) -> Any:
        answer = rpc("tools/call", {"name": name, "arguments": sent}, who)
        assert answer.status_code == 200, answer.status_code
        return answer.json()["result"]

    return call


def entry(repo: str = "you/tea-timer", **more: Any) -> dict[str, Any]:
    """Make one repo's part of a report: 5 open, after 2 filed and 3 closed."""
    return {
        "repo": repo,
        "open": 5,
        "from": "2026-01-15T10:00:00Z",
        "hours": [[0, 2, 0], [9, 0, 3]],
    } | more


QUESTION = {
    "text": "Is the kettle on?",
    "app": "aibo://session/session_abc",
    "web": "https://claude.ai/code/session_abc",
}
