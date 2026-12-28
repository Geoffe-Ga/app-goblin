"""The web app: one MCP address, behind the Workshop's sign-in.

It speaks the small part of MCP that the board needs, without sessions. Nothing that a
caller sends is ever logged.
"""

import asyncio
import json
import os
import sqlite3
from collections.abc import Callable, Mapping
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from drain_board.grants import (
    OFFERED,
    PRODUCT,
    AccountService,
    Authorizer,
    Grant,
    RefusedError,
)
from drain_board.reports import BadReportError, read_repo
from drain_board.store import Store
from drain_board.tools import BY_NAME, PAGE_URI, TOOLS, Call, utc_now

SITE = "https://geoffe-gallinger.com"
PATH = f"/workshop/{PRODUCT}-goblin/mcp"
METADATA = f"/.well-known/oauth-protected-resource{PATH}"
MAX_REQUEST_BYTES = 256 * 1024
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
NO_STORE = {"Cache-Control": "no-store"}
CHALLENGE = f'Bearer resource_metadata="{SITE}{METADATA}", scope="{" ".join(OFFERED)}"'
INSTRUCTIONS = (
    "This is App Goblin's board of the person's drains: coding agents that work a "
    "repo's issues down to zero. It holds counts and open questions for the repos that "
    "the person added on their page, and for no others. Never name, count or report "
    "another repo here. drain_show_dashboard draws the three busiest as a card."
)
PAGE_TYPE = "text/html;profile=mcp-app"


class RpcError(Exception):
    """A JSON-RPC error with a fixed text."""

    def __init__(self, code: int, message: str) -> None:
        """Keep the code and the words to answer with."""
        super().__init__(message)
        self.code = code
        self.message = message


def initialize(params: Mapping[str, Any], _grant: Grant) -> dict[str, Any]:
    """Greet a client in the newest version that both know."""
    asked = params.get("protocolVersion")
    return {
        "protocolVersion": asked if asked in VERSIONS else VERSIONS[0],
        "capabilities": {"tools": {}, "resources": {}},
        "serverInfo": {
            "name": "app-goblin-drains",
            "title": "App Goblin drains",
            "version": "1.0.0",
        },
        "instructions": INSTRUCTIONS,
    }


def list_tools(_params: Mapping[str, Any], grant: Grant) -> dict[str, Any]:
    """List only what this grant may call."""
    return {"tools": [tool.listing() for tool in TOOLS if tool.scope in grant.scopes]}


def list_pages(_params: Mapping[str, Any], _grant: Grant) -> dict[str, Any]:
    """List the one page that a chat can draw."""
    return {
        "resources": [
            {"uri": PAGE_URI, "name": "App Goblin drains", "mimeType": PAGE_TYPE}
        ]
    }


def read_page(params: Mapping[str, Any], _grant: Grant) -> dict[str, Any]:
    """Give the page's file. It's the same for everyone and holds no data."""
    if params.get("uri") != PAGE_URI:
        raise RpcError(-32002, "Resource not found")
    html = files("drain_board").joinpath("page.html").read_text(encoding="utf-8")
    return {"contents": [{"uri": PAGE_URI, "mimeType": PAGE_TYPE, "text": html}]}


SIMPLE: dict[str, Callable[[Mapping[str, Any], Grant], dict[str, Any]]] = {
    "initialize": initialize,
    "ping": lambda _params, _grant: {},
    "tools/list": list_tools,
    "resources/list": list_pages,
    "resources/read": read_page,
}


class Board:
    """The board's one address."""

    def __init__(
        self,
        store: Store,
        authorize: Authorizer,
        clock: Callable[[], datetime] = utc_now,
        first_repos: tuple[str, ...] = (),
    ) -> None:
        """Bring the store, the sign-in check, a clock and the owner's first repos."""
        self._first_repos = first_repos
        self._store = store
        self._authorize = authorize
        self._clock = clock

    def call_tool(self, params: Mapping[str, Any], grant: Grant) -> dict[str, Any]:
        """Run one tool for one account."""
        tool = BY_NAME.get(str(params.get("name")))
        if tool is None:
            raise RpcError(-32602, "Unknown tool")
        if tool.scope not in grant.scopes:
            raise RefusedError(403)
        if self._first_repos:
            self._store.start(grant.account, self._first_repos)
        sent = params.get("arguments") or {}
        try:
            words, data = tool.run(Call(self._store, grant, sent, self._clock()))
        except BadReportError as problem:
            text = [{"type": "text", "text": str(problem)}]
            return {"content": text, "isError": True}
        return {"content": [{"type": "text", "text": words}], "structuredContent": data}

    def answer(self, method: str, params: Mapping[str, Any], grant: Grant) -> Any:
        """Answer one request."""
        if method == "tools/call":
            return self.call_tool(params, grant)
        if method not in SIMPLE:
            raise RpcError(-32601, "Method not found")
        return SIMPLE[method](params, grant)

    async def respond(self, request: Request[Any]) -> Response:
        """Check who asks before reading what they ask."""
        if request.headers.get("origin", SITE) != SITE:
            raise RefusedError(403)
        bearer = request.headers.get("authorization", "")
        grant = await asyncio.to_thread(self._authorize, bearer)
        if not grant.scopes:
            raise RefusedError(403)
        if request.method != "POST":
            return Response(status_code=405, headers=NO_STORE | {"Allow": "POST"})
        message = read_message(await read_body(request))
        if "id" not in message:
            return Response(status_code=202, headers=NO_STORE)
        reply: dict[str, Any] = {"jsonrpc": "2.0", "id": message["id"]}
        try:
            reply["result"] = await asyncio.to_thread(
                self.answer, message["method"], message.get("params") or {}, grant
            )
        except RpcError as error:
            reply["error"] = {"code": error.code, "message": error.message}
        return JSONResponse(reply, headers=NO_STORE)

    async def endpoint(self, request: Request[Any]) -> Response:
        """Turn every refusal into its status, and nothing more."""
        try:
            return await self.respond(request)
        except RefusedError as refused:
            headers = NO_STORE.copy()
            if refused.status == 401:
                headers["WWW-Authenticate"] = CHALLENGE
            return Response(status_code=refused.status, headers=headers)
        except sqlite3.Error:
            return Response(status_code=503, headers=NO_STORE)


async def read_body(request: Request[Any]) -> bytes:
    """Read the request, and stop as soon as it's too long."""
    kind = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if kind != "application/json":
        raise RefusedError(415)
    body = bytearray()
    async for part in request.stream():
        body += part
        if len(body) > MAX_REQUEST_BYTES:
            raise RefusedError(413)
    return bytes(body)


def read_message(body: bytes) -> dict[str, Any]:
    """Read one JSON-RPC message."""
    try:
        message = json.loads(body)
    except (ValueError, RecursionError):
        raise RefusedError(400) from None
    if (
        not isinstance(message, dict)
        or message.get("jsonrpc") != "2.0"
        or not isinstance(message.get("method"), str)
        or not isinstance(message.get("params") or {}, dict)
        or ("id" in message and type(message["id"]) not in (int, str))
    ):
        raise RefusedError(400)
    return message


async def health(_request: Request[Any]) -> Response:
    """Tell the host that the service is up."""
    return JSONResponse({"ok": True}, headers=NO_STORE)


async def metadata(_request: Request[Any]) -> Response:
    """Say where to sign in."""
    return JSONResponse(
        {
            "resource": SITE + PATH,
            "authorization_servers": [os.environ["CLERK_ISSUER"]],
            "scopes_supported": list(OFFERED),
            "bearer_methods_supported": ["header"],
        },
        headers=NO_STORE,
    )


def make_app(
    store: Store,
    authorize: Authorizer,
    clock: Callable[[], datetime] = utc_now,
    first_repos: tuple[str, ...] = (),
) -> Starlette:
    """Put the pieces together."""
    board = Board(store, authorize, clock, first_repos)
    return Starlette(
        routes=[
            Route("/healthz", health, methods=["GET"]),
            Route(METADATA, metadata, methods=["GET"]),
            Route(PATH, board.endpoint, methods=["GET", "POST", "DELETE"]),
        ]
    )


def create_app() -> Starlette:
    """Build the app from the service's settings. It won't start without them."""
    issuer = os.environ["CLERK_ISSUER"]
    if not issuer.startswith("https://"):
        problem = "CLERK_ISSUER has to be an https address."
        raise ValueError(problem)
    service = AccountService(
        os.environ["CREEKMASONS_PRIVATE_ORIGIN"], os.environ["WORKSHOP_SERVICE_KEY"]
    )
    # The owner's own choice, made before the page could take it. A wrong name stops the
    # start, and nothing here ever adds another. They go to the first account that comes
    # in, so the owner signs in before anybody else is invited.
    named = os.environ.get("DRAIN_BOARD_FIRST_REPOS", "").replace(",", " ").split()
    first_repos = tuple(read_repo(name) for name in named)
    store = Store(Path(os.environ["DRAIN_BOARD_FILE"]))
    return make_app(store, service, first_repos=first_repos)
