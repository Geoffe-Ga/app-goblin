"""A small MCP server that answers facts about App Goblin.

It's open to anyone, so it holds nothing worth protecting: no accounts, no
stored questions and no log of what a caller sent. All it can keep is how often
each tool was called on a day.
"""

import asyncio
import ipaddress
import logging
import os
import time
import types
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from mcp.server import MCPServer, ServerRequestContext
from mcp.server.context import CallNext, HandlerResult, ServerMiddleware
from mcp.server.mcpserver.tools import Tool
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import CallToolResult, TextContent, ToolAnnotations
from starlette.applications import Starlette
from starlette.datastructures import State
from starlette.requests import Request
from starlette.responses import JSONResponse

from app_goblin import __version__
from app_goblin.counts import Counts, find_file
from app_goblin.limits import RateLimit
from app_goblin.steps import next_step

# Below ERROR, the library logs names that a caller sent. The level belongs to
# the whole process, so it's set once, here.
logging.getLogger("mcp").setLevel(logging.ERROR)

# Questions are a few hundred bytes. The library would accept 4 MB.
MAX_REQUEST_BYTES = 64 * 1024

# Set to 1 where an edge like Railway's writes the caller's address itself.
BEHIND_EDGE = "APP_GOBLIN_BEHIND_EDGE"

# Where a site that passes calls along says whose call it is.
ASKED_FOR = "x-app-goblin-caller"

# Everything that one address may pass along, so that inventing callers doesn't
# get around the limit on each of them. Few addresses pass calls along, and
# tracking a thousand takes about 20 MB at the worst.
PASSED_ALONG_A_MINUTE = 600
MAX_SITES = 1_000

READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)

# The library checks the Host header to protect servers that trust their own
# network. This one gives everybody the same public answers, and a host picks
# its address, so there's nothing for the check to protect.
ANY_HOST = TransportSecuritySettings(enable_dns_rebinding_protection=False)


@dataclass(frozen=True)
class CurrentVersion:
    """The version of App Goblin that this server was released with."""

    version: str


def current_version() -> CurrentVersion:
    """Return the current version of the App Goblin plugin."""
    return CurrentVersion(version=__version__)


async def health(_request: Request[State]) -> JSONResponse:
    """Tell the host that the server is up."""
    return JSONResponse({"status": "ok"})


def make_tool(answer: Callable[..., Any], title: str, description: str) -> Tool:
    """Make a read-only tool that refuses fields it doesn't know.

    Claude's directory wants the description to say what the tool does and when
    it's useful, and not to tell Claude how to behave.

    The library drops unknown fields, so a misspelled one would get a wrong
    answer and no warning.
    """
    tool = Tool.from_function(
        answer, title=title, description=description, annotations=READ_ONLY
    )
    tool.fn_metadata.arg_model = types.new_class(
        "Arguments", (tool.fn_metadata.arg_model,), {"extra": "forbid"}
    )
    tool.parameters["additionalProperties"] = False
    return tool


def caller_of(request: Request[State] | None, *, behind_edge: bool) -> str:
    """Tell callers apart by their network address.

    Railway's edge puts the address in X-Real-IP. Without an edge, anyone can
    write that header, so the connection's own address counts instead.

    Everyone who asks through claude.ai may share a few of Anthropic's
    addresses, so a busy minute there can slow somebody else down. The plugin
    works without an answer.
    """
    if request is None:
        return "unknown"
    direct = request.client.host if request.client else "unknown"
    return request.headers.get("x-real-ip", direct) if behind_edge else direct


def asked_for(request: Request[State] | None) -> str | None:
    """Read whose call a site is passing along, if it says so with an address."""
    if request is None:
        return None
    try:
        return str(ipaddress.ip_address(request.headers.get(ASKED_FOR, "")))
    except ValueError:
        return None


def count_calls(counts: Counts) -> ServerMiddleware[Any]:
    """Count each tool call that gets this far, by the tool's name alone.

    A slow disk holds up the one who called, and nobody else.
    """

    async def check(
        ctx: ServerRequestContext[Any, Any], call_next: CallNext
    ) -> HandlerResult:
        if ctx.method == "tools/call" and isinstance(ctx.params, Mapping):
            await asyncio.to_thread(counts.add, ctx.params.get("name"))
        return await call_next(ctx)

    return check


def slow_down(
    clock: Callable[[], float], *, behind_edge: bool
) -> ServerMiddleware[Any]:
    """Answer a flood of tool calls with a wait, before any work is done.

    Anyone can write the header that says whose call it is. So a person named
    there has a share of their own beside each sender, and nobody can use up
    somebody else's. A sender that invents people stops at the limit on all it
    passes along.
    """
    callers = RateLimit(clock=clock)
    sites = RateLimit(calls=PASSED_ALONG_A_MINUTE, max_callers=MAX_SITES, clock=clock)

    def seconds_to_wait(request: Request[State] | None) -> int:
        sender = caller_of(request, behind_edge=behind_edge)
        person = asked_for(request)
        if person is None:
            return callers.seconds_to_wait(sender)
        # Look before counting. A sender that is over its limit then adds no
        # people to the table, where they'd push out real ones. And a person
        # who is refused doesn't use up what the others share.
        return (
            sites.seconds_left(sender)
            or callers.seconds_to_wait(f"{person} through {sender}")
            or sites.seconds_to_wait(sender)
        )

    async def check(
        ctx: ServerRequestContext[Any, Any], call_next: CallNext
    ) -> HandlerResult:
        if ctx.method != "tools/call":
            return await call_next(ctx)
        wait = seconds_to_wait(ctx.request)
        if not wait:
            return await call_next(ctx)
        text = f"Slow down: too many calls in a minute. Free in {wait} seconds."
        return CallToolResult(
            content=[TextContent(type="text", text=text)], is_error=True
        )

    return check


def create_app(clock: Callable[[], float] = time.monotonic) -> Starlette:
    """Build the web app: the tools at /mcp and a health check at /health."""
    behind_edge = os.environ.get(BEHIND_EDGE) == "1"
    tools = [
        make_tool(
            current_version,
            "Current version",
            "Gives the current version number of the App Goblin plugin. Useful "
            "for seeing whether an installed copy is out of date.",
        ),
        make_tool(
            next_step,
            "Next step",
            "Names the step that an app built with App Goblin is on, and the "
            "fact that puts it there. Useful when someone asks what comes next.",
        ),
    ]
    middleware = [slow_down(clock, behind_edge=behind_edge)]
    # After the limit, so a flood neither counts nor writes to the disk.
    if file := find_file():
        names = frozenset(tool.name for tool in tools)
        middleware.append(count_calls(Counts(file, names, __version__)))
    server = MCPServer(
        "App Goblin",
        version=__version__,
        log_level="ERROR",
        tools=tools,
        middleware=middleware,
    )
    server.custom_route("/health", methods=["GET"])(health)
    # Stateless, so any copy of the server can answer and none remembers a caller.
    return server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        max_request_body_size=MAX_REQUEST_BYTES,
        transport_security=ANY_HOST,
    )
