"""A made-up app whose answers are easy to follow. A test runs a copy of this file.

Its data is new on every start, apart from what it keeps in a file.
"""

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

CRASH = "nowhere"
KEPT = Path("kept.txt")
BOOKED = ["Ana"]


class Handler(BaseHTTPRequestHandler):
    """Answers a few addresses."""

    def answer(self) -> None:
        """Send back what an address stands for."""
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path == CRASH:
            os._exit(1)
        if self.path == "/book" and self.headers["Content-Type"] == "application/json":
            BOOKED.append(json.loads(body)["name"])
        status, answer = list_answers(self.headers).get(self.path, (404, None))
        held = answer if isinstance(answer, str) else json.dumps(answer)
        held = "" if answer is None else held
        self.send_response(status)
        self.send_header("Content-Length", str(len(held)))
        self.end_headers()
        self.wfile.write(held.encode())

    do_GET = do_POST = answer  # noqa: N815 - the names that the library looks for

    def log_message(self, *_: Any) -> None:
        """Keep the test's output clean."""


def list_answers(headers: Any) -> dict[str, tuple[int, Any]]:
    """Return what each address answers, for whoever asks."""
    who = headers["X-Name"]
    return {
        "/book": (201, None),
        "/booked": (200, [{"name": name} for name in BOOKED]),
        "/clock": (200, {"at": time.time_ns(), "zone": "UTC"}),
        "/kept": (200, [1] * len(KEPT.read_text(encoding="utf-8"))),
        "/me": (200, {"name": who, "mark": headers["X-App"]}),
        "/mine": (200, {"data": [who] if who else []}),
        "/names": (200, sorted(os.environ)),
        "/page": (200, "<h1>Hello</h1>"),
        "/one": (200, 1),
        "/broken": (500, "Traceback"),
    }


if __name__ == "__main__":
    with KEPT.open("a", encoding="utf-8") as kept:
        kept.write("x")
    print("ready to listen")
    HTTPServer(("", int(sys.argv[1])), Handler).serve_forever()
