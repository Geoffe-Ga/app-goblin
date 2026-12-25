"""A small MCP server that answers facts about App Goblin.

It's open to anyone, so it holds nothing worth protecting: no accounts, no
stored questions and no log of what a caller sent.
"""

import logging
from dataclasses import dataclass

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ToolAnnotations
from starlette.applications import Starlette
from starlette.datastructures import State
from starlette.requests import Request
from starlette.responses import JSONResponse

from app_goblin import __version__

# Questions are a few hundred bytes. The library would accept 4 MB.
MAX_REQUEST_BYTES = 64 * 1024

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


def create_app() -> Starlette:
    """Build the web app: the tools at /mcp and a health check at /health."""
    # Below ERROR, the library logs names that a caller sent.
    logging.getLogger("mcp").setLevel(logging.ERROR)
    server = MCPServer("App Goblin", version=__version__, log_level="ERROR")
    server.add_tool(current_version, title="Current version", annotations=READ_ONLY)
    server.custom_route("/health", methods=["GET"])(health)
    # Stateless, so any copy of the server can answer and none remembers a caller.
    return server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        max_request_body_size=MAX_REQUEST_BYTES,
        transport_security=ANY_HOST,
    )
