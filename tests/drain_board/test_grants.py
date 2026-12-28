"""The sign-in check, against a pretend account service on this computer."""

import json
import re
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import pytest

from drain_board import grants
from drain_board.grants import READ, AccountService, RefusedError

KEY = "k" * 40
GOOD = {"account_id": "person-1", "scopes": [READ, "mood:read", 7], "time_zone": "UTC"}


class Pretend(BaseHTTPRequestHandler):
    """Answer with what the test set, and remember what was asked."""

    status = 200
    body = b""
    asked: ClassVar[list[tuple[str, str | None, str | None]]] = []

    def answer(self) -> None:
        """Answer."""
        key = self.headers.get("X-Creekmasons-Service-Key")
        self.asked.append((self.path, self.headers.get("Authorization"), key))
        self.send_response(self.status)
        self.send_header("Content-Length", str(len(self.body)))
        self.end_headers()
        self.wfile.write(self.body)

    do_POST = answer  # noqa: N815 - the name that the library looks for

    def log_message(self, format: str, *args: object) -> None:
        """Stay quiet."""


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Iterator[AccountService]:
    """Run the pretend service. Only here may plain HTTP reach this computer."""
    Pretend.asked = []
    server = HTTPServer(("127.0.0.1", 0), Pretend)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(grants, "ORIGIN", re.compile(r"http://127\.0\.0\.1:\d+"))
    yield AccountService(f"http://127.0.0.1:{server.server_port}", KEY)
    server.shutdown()
    server.server_close()


def test_a_good_token_becomes_a_grant(service: AccountService) -> None:
    Pretend.status, Pretend.body = 200, json.dumps(GOOD).encode()
    grant = service("Bearer oat_abc")
    assert grant.scopes == {READ}
    assert "person-1" not in grant.account
    asked = ("/api/internal/pilot/drain/authorize", "Bearer oat_abc", KEY)
    assert Pretend.asked == [asked]


def test_a_token_that_looks_wrong_is_never_passed_on(service: AccountService) -> None:
    for bearer in ("", "Bearer abc", "Basic oat_abc", "Bearer oat_a b"):
        with pytest.raises(RefusedError, match="401"):
            service(bearer)
    assert not Pretend.asked


@pytest.mark.parametrize(
    ("status", "body", "refused"),
    [
        (401, b"{}", 401),
        (403, b"{}", 403),
        (404, b"{}", 503),
        (200, b"[]", 503),
        (200, b"not json", 503),
        (200, b'{"account_id":"","scopes":[]}', 503),
        (200, b'{"account_id":"a"}', 503),
    ],
)
def test_every_other_answer_is_a_refusal(
    service: AccountService, status: int, body: bytes, refused: int
) -> None:
    Pretend.status, Pretend.body = status, body
    with pytest.raises(RefusedError, match=str(refused)):
        service("Bearer oat_abc")


@pytest.mark.parametrize(
    "origin", ["http://example.com", "ftp://a.railway.internal", "https://a/b", ""]
)
def test_the_token_never_travels_in_the_open(origin: str) -> None:
    with pytest.raises(ValueError, match="address"):
        AccountService(origin, KEY)


def test_a_grant_without_a_zone_uses_utc() -> None:
    assert grants.read_grant(b'{"account_id":"a","scopes":[]}').time_zone == "UTC"
