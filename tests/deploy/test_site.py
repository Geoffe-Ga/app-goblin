"""A live app is asked the way a stranger's browser would, and nobody else is."""

import socket
import threading
from collections.abc import Iterator
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from goblin.deploy.site import (
    LONGEST,
    Answer,
    BadAddressError,
    clean_address,
    open_site,
)


class Pages(BaseHTTPRequestHandler):
    """A small site on this computer."""

    def answer(self) -> None:
        """Answer every request by its path."""
        status = {"/": 200, "/long": 200, "/away": 302}.get(self.path, 404)
        body = b"x" * (LONGEST + 5) if self.path == "/long" else self.command.encode()
        self.send_response(status)
        self.send_header("Location", "/")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        # The reader stops halfway through a long page.
        with suppress(ConnectionError):
            self.wfile.write(body)

    def log_message(self, *_: object) -> None:
        """Keep the test's output clean."""


for method in ("GET", "POST"):
    setattr(Pages, f"do_{method}", Pages.answer)


@pytest.fixture(name="address")
def run_site(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Run the site, reached directly even where a proxy is set."""
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setenv("NO_PROXY", "*")
    with HTTPServer(("127.0.0.1", 0), Pages) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}"
        server.shutdown()


def test_reads_a_page(address: str) -> None:
    """The text is there to look for the mark in."""
    ask = open_site(address)

    assert ask("GET", "/") == Answer(200, "GET")
    assert ask("POST", "/") == Answer(200, "POST")


def test_a_refusal_is_an_answer(address: str) -> None:
    """The check for closed sign-ups counts on one."""
    assert open_site(address)("GET", "/missing") == Answer(404, leads_to="/")


def test_never_follows_a_redirect(address: str) -> None:
    """It could lead to a site that isn't the app."""
    assert open_site(address)("GET", "/away") == Answer(302, leads_to="/")


def test_reads_only_so_much(address: str) -> None:
    """A huge answer can't fill the memory."""
    assert len(open_site(address)("GET", "/long").text) == LONGEST


def test_no_answer_is_said_as_such(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nobody listens on a port that was just given up."""
    monkeypatch.setenv("no_proxy", "*")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    answer = open_site(f"http://127.0.0.1:{port}")("GET", "/")

    assert answer == Answer(None)
    assert not answer.went_well
    assert str(answer) == "gave no answer"


def test_tidies_an_address() -> None:
    """People copy it with a slash, and phones start it with a capital."""
    assert clean_address(" Https://Salon-2.up.railway.app/ ") == (
        "https://salon-2.up.railway.app"
    )


@pytest.mark.parametrize(
    "address",
    [
        "http://salon.up.railway.app",
        "https://localhost",
        "https://127.0.0.1",
        "https://10.0.0.1/",
        "https://me@salon.up.railway.app",
        "https://salon.up.railway.app:8443",
        "https://salon.up.railway.app/admin",
        "https://salon.up.railway.app?x=1",
        "salon.up.railway.app",
        "https://-salon.railway.app",
        "",
    ],
)
def test_refuses_what_isnt_a_live_apps_address(address: str) -> None:
    """A made-up address could point the check at something else."""
    with pytest.raises(BadAddressError, match="Write the address like https://"):
        clean_address(address)
