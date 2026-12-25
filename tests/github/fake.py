"""A pretend GitHub that runs on this computer, so no test needs the network."""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


@dataclass
class Answer:
    """What the pretend GitHub sends back."""

    status: int = 200
    body: Any = None
    headers: dict[str, str] = field(default_factory=dict)

    def payload(self) -> bytes:
        """Return the bytes to send: raw text as it is, anything else as JSON."""
        if self.body is None:
            return b""
        text = self.body if isinstance(self.body, str) else json.dumps(self.body)
        return text.encode()


@dataclass
class Received:
    """One request the pretend GitHub was sent."""

    method: str
    path: str
    headers: dict[str, str]
    body: Any


@dataclass
class FakeGitHub:
    """Answers set by a test, and the requests that arrived."""

    url: str = ""
    answers: dict[tuple[str, str], Answer] = field(default_factory=dict)
    received: list[Received] = field(default_factory=list)

    def on(self, method: str, path: str, answer: Answer) -> None:
        """Set the answer to one address."""
        self.answers[method, path] = answer

    def changes(self) -> list[tuple[str, str, Any]]:
        """Return every request that arrived and wasn't only a question."""
        return [
            (request.method, request.path, request.body)
            for request in self.received
            if request.method != "GET"
        ]

    def answer(self, request: Received) -> Answer:
        """Remember a request and look its answer up."""
        self.received.append(request)
        missing = Answer(404, {"message": "Not Found"})
        return self.answers.get((request.method, request.path), missing)


def _handler(fake: FakeGitHub) -> type[BaseHTTPRequestHandler]:
    """Build the request handler for one pretend GitHub."""

    class Handler(BaseHTTPRequestHandler):
        """Passes each request to the pretend GitHub."""

        def reply(self) -> None:
            """Read the request and send the answer that was set."""
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            headers = {name.lower(): value for name, value in self.headers.items()}
            body = json.loads(raw) if raw else None
            answer = fake.answer(Received(self.command, self.path, headers, body))
            payload = answer.payload()
            self.send_response(answer.status)
            length = {"Content-Length": str(len(payload))}
            for name, value in (length | answer.headers).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(payload)

        def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
            """Keep the test output quiet."""

    for method in ("GET", "POST", "PATCH", "PUT", "DELETE"):
        setattr(Handler, f"do_{method}", Handler.reply)
    return Handler


@contextmanager
def running() -> Iterator[FakeGitHub]:
    """Run a pretend GitHub on a free port until the test ends."""
    fake = FakeGitHub()
    with ThreadingHTTPServer(("127.0.0.1", 0), _handler(fake)) as server:
        fake.url = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            yield fake
        finally:
            server.shutdown()
            thread.join()


@dataclass(frozen=True)
class Listing:
    """How a pretend list is asked for and sent."""

    query: str = ""
    links: bool = True
    # GitHub wraps some lists in an object that also counts them.
    inside: str | None = None


def set_pages(fake: FakeGitHub, path: str, items: list[Any], **how: Any) -> None:
    """Answer with a long list the way GitHub does: in pages, then an empty one.

    The options are the parts of a Listing.
    """
    listing = Listing(**how)
    size = 100
    pages = [items[start : start + size] for start in range(0, len(items), size)]
    for number, page in enumerate([*pages, []], start=1):
        more = listing.links and number < len(pages)
        headers = {"Link": f'<{fake.url}/next>; rel="next"'} if more else {}
        body = (
            {"total_count": len(items), listing.inside: page}
            if listing.inside
            else page
        )
        address = f"{path}?{listing.query}per_page={size}&page={number}"
        fake.on("GET", address, Answer(body=body, headers=headers))


def issue(number: int, **changes: Any) -> dict[str, Any]:
    """Make up an issue as GitHub sends it."""
    return {
        "id": 9000 + number,
        "number": number,
        "title": f"Issue {number}",
        "state": "open",
        "body": "Words",
        "labels": [{"name": "Bug", "color": "ff0000"}],
        "html_url": f"https://github.com/o/r/issues/{number}",
        "user": {"login": "someone", "type": "User"},
        "author_association": "OWNER",
    } | changes
