"""The plugin knows where the server is, and nothing in it counts on that."""

import json
from pathlib import Path
from urllib.parse import urlsplit

PLUGIN = Path(__file__).parents[2] / "plugin"


def test_points_at_one_open_server_over_https() -> None:
    """No key goes along, because everyone who installs this can read the file."""
    settings = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
    ((name, server),) = settings["mcpServers"].items()
    address = urlsplit(server["url"])

    assert name == "app-goblin"
    assert set(server) == {"type", "url"}
    assert server["type"] == "http"
    assert (address.scheme, address.netloc) == ("https", "geoffe-gallinger.com")
    assert address.path == "/workshop/app-goblin/mcp"
    assert address.query == ""


def test_nothing_else_in_the_plugin_holds_the_address() -> None:
    """A move changes one line, and no step stops when the server is down."""
    settings = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
    host = urlsplit(settings["mcpServers"]["app-goblin"]["url"]).hostname
    others = [
        path
        for path in PLUGIN.rglob("*")
        if path.is_file()
        and path.name != ".mcp.json"
        and "__pycache__" not in path.parts
    ]

    assert host
    assert others
    assert [path.name for path in others if host.encode() in path.read_bytes()] == []
