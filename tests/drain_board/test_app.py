"""The address itself: who gets in, and what it speaks."""

import re
import sqlite3
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from drain_board import app
from drain_board.app import METADATA, PATH, SITE
from drain_board.tools import PAGE_URI

from .conftest import Call

PAGE = Path(app.__file__).with_name("page.html")
DUET = {"Authorization": "Bearer oat_duet"}
# workshop-dashboard/drains/build.mjs in Geoffe-Ga/geoffe-gallinger hashes the page with
# these words where the hash goes.
MADE = re.compile(r'(<meta name="made" content="sha256 )([0-9a-f]{64})(">)')
UNMADE = r"\1@@MADE@@\3"
PING = {"jsonrpc": "2.0", "id": 1, "method": "ping"}


def test_a_stranger_is_told_where_to_sign_in(web: TestClient) -> None:
    refused = web.post(PATH, json=PING)
    assert refused.status_code == 401
    told = refused.headers["www-authenticate"]
    assert f'resource_metadata="{SITE}{METADATA}"' in told
    # An assistant is never told of the permission that only the page has.
    assert told.endswith('scope="drain:read drain:write"')
    assert not refused.content


def test_a_grant_for_nothing_gets_nothing(rpc: Call) -> None:
    assert rpc("ping", who="nothing").status_code == 403


def test_other_sites_are_refused_before_the_token_is_checked(web: TestClient) -> None:
    for origin, status in (("https://example.com", 403), (SITE, 200)):
        sent = web.post(PATH, json=PING, headers=DUET | {"Origin": origin})
        assert sent.status_code == status


def test_metadata_and_health_need_no_sign_in(
    web: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLERK_ISSUER", "https://clerk.example.test")
    said = web.get(METADATA).json()
    assert said["resource"] == SITE + PATH
    assert said["authorization_servers"] == ["https://clerk.example.test"]
    assert said["scopes_supported"] == ["drain:read", "drain:write"]
    assert web.get("/healthz").json() == {"ok": True}


def test_it_greets_in_a_version_that_both_know(rpc: Call) -> None:
    for asked, got in (("2025-06-18", "2025-06-18"), ("1999-01-01", "2025-11-25")):
        said = rpc("initialize", {"protocolVersion": asked}).json()["result"]
        assert said["protocolVersion"] == got
        assert "for no others" in said["instructions"]


def test_each_sign_in_sees_its_own_tools(rpc: Call) -> None:
    def names(who: str) -> set[str]:
        return {t["name"] for t in rpc("tools/list", who=who).json()["result"]["tools"]}

    shared = {"drain_show_dashboard", "drain_show_history", "drain_list_repos"}
    assert names("duet") == shared | {"drain_report"}
    assert names("page") == shared | {"drain_add_repo", "drain_remove_repo"}


def test_a_chat_can_draw_the_card(rpc: Call) -> None:
    tools = {t["name"]: t for t in rpc("tools/list").json()["result"]["tools"]}
    card = tools["drain_show_dashboard"]
    assert card["_meta"]["ui"] == {"resourceUri": PAGE_URI}
    assert card["annotations"]["readOnlyHint"]
    assert tools["drain_show_history"]["_meta"]["ui"] == {"visibility": ["app"]}
    listed = rpc("resources/list").json()["result"]["resources"]
    assert [page["uri"] for page in listed] == [PAGE_URI]
    page = rpc("resources/read", {"uri": PAGE_URI}).json()["result"]["contents"][0]
    assert page["mimeType"] == "text/html;profile=mcp-app"
    assert page["text"] == PAGE.read_text(encoding="utf-8")


def test_an_edit_to_the_copied_page_is_noticed() -> None:
    """The site's build writes the hash, and a slip here can't keep it right."""
    page = PAGE.read_text(encoding="utf-8")
    [(_, recorded, _)] = MADE.findall(page)
    assert sha256(MADE.sub(UNMADE, page).encode()).hexdigest() == recorded


def test_what_it_does_not_know_is_an_error(rpc: Call) -> None:
    def code(method: str, **params: Any) -> int:
        number: int = rpc(method, params).json()["error"]["code"]
        return number

    assert code("prompts/list") == -32601
    assert code("tools/call", name="drain_everything") == -32602
    assert code("resources/read", uri="ui://other") == -32002


@pytest.mark.parametrize(
    ("body", "status"),
    [
        (b"{", 400),
        (b"[]", 400),
        (b'{"jsonrpc":"2.0","id":1}', 400),
        (b'{"jsonrpc":"2.0","id":null,"method":"ping"}', 400),
        (b'{"jsonrpc":"2.0","id":1,"method":"ping","params":[1]}', 400),
        (b'{"jsonrpc":"2.0","method":"notifications/initialized"}', 202),
        (b" " * (app.MAX_REQUEST_BYTES + 1), 413),
    ],
)
def test_requests_that_make_no_sense(web: TestClient, body: bytes, status: int) -> None:
    headers = DUET | {"Content-Type": "application/json"}
    assert web.post(PATH, content=body, headers=headers).status_code == status


def test_only_json_is_read_and_only_by_post(web: TestClient) -> None:
    form = DUET | {"Content-Type": "text/plain"}
    assert web.post(PATH, content=b"{}", headers=form).status_code == 415
    assert web.get(PATH, headers=DUET).status_code == 405


def test_arguments_must_be_an_object(rpc: Call) -> None:
    sent = {"name": "drain_list_repos", "arguments": [1]}
    assert rpc("tools/call", sent).json()["result"]["isError"]


def test_a_broken_disk_says_so_and_no_more(
    rpc: Call, monkeypatch: pytest.MonkeyPatch, store: Any
) -> None:
    def broken(_account: str) -> None:
        raise sqlite3.OperationalError("/data/drains.sqlite is full")

    monkeypatch.setattr(store, "read", broken)
    failed = rpc("tools/call", {"name": "drain_show_dashboard"})
    assert (failed.status_code, failed.content) == (503, b"")


def test_it_starts_only_with_its_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLERK_ISSUER", "https://clerk.example.test")
    monkeypatch.setenv("CREEKMASONS_PRIVATE_ORIGIN", "https://accounts.example.test")
    monkeypatch.setenv("WORKSHOP_SERVICE_KEY", "k" * 40)
    monkeypatch.setenv("DRAIN_BOARD_FILE", str(tmp_path / "drains.sqlite"))
    assert TestClient(app.create_app()).get("/healthz").status_code == 200
    monkeypatch.setenv("DRAIN_BOARD_FIRST_REPOS", "you/tea-timer,you/moss-garden you/a")
    given: list[Any] = []
    monkeypatch.setattr(
        app, "make_app", lambda *_, first_repos: given.extend(first_repos)
    )
    app.create_app()
    assert given == ["you/tea-timer", "you/moss-garden", "you/a"]
    monkeypatch.setenv("DRAIN_BOARD_FIRST_REPOS", "tea-timer")
    with pytest.raises(ValueError, match="owner/name"):
        app.create_app()
    monkeypatch.setenv("WORKSHOP_SERVICE_KEY", "short")
    with pytest.raises(ValueError, match="key is missing"):
        app.create_app()
    monkeypatch.setenv("CLERK_ISSUER", "http://clerk.example.test")
    with pytest.raises(ValueError, match="https"):
        app.create_app()
