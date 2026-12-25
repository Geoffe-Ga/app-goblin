"""A pretend host that keeps the sample app live, and people who use it all the time.

The host puts a new version online the way a real one does: it starts it next to the
old one, waits until it answers, and only then sends visitors there.
"""

import re
import threading
from collections.abc import Iterator
from concurrent.futures import Executor, Future, ThreadPoolExecutor, wait
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from goblin.rescue.repair.replay import Start, ask, run_copy

from tests.rescue.sample import ANSWERS, git

# What people do in the app, over and over. None of it goes through a hole.
VISITS = (
    (None, "GET /api/tables/classes"),
    ("a member", "GET /api/tables/bookings"),
    ("a member", "GET /api/bookings/1"),
    ("another member", "GET /api/bookings/2"),
    ("an admin", "GET /api/tables/members"),
    ("an admin", "POST /api/classes/1/reopen"),
)
HELD = re.compile(r"\b([A-Z_]+_(?:KEY|URL))\s*=\s*\"?([^\s\";]+)")
USED = ("PAYMENTS_SECRET_KEY", "DATABASE_URL", "RESEND_API_KEY")


@dataclass
class Host:
    """Where the app is live, with its settings and the services behind its keys."""

    app: Path
    versions: Path
    settings: dict[str, str] = field(default_factory=dict)
    # Every key that still opens something.
    opens: set[str] = field(default_factory=set)
    keys: dict[str, str] = field(default_factory=dict)
    port: int = 0
    # One visit or one switch at a time, so that no visit is cut off halfway.
    turn: threading.Lock = field(default_factory=threading.Lock)
    running: AbstractContextManager[int] | None = None
    count: int = 0

    def deploy(self) -> None:
        """Put the main branch online, and take the old version down afterwards."""
        self.count += 1
        folder = self.versions / str(self.count)
        git(self.app, "worktree", "add", "--quiet", "--detach", str(folder), "main")
        start = Start(("python3", "server/main.py"), {"PORT": "{port}"} | self.settings)
        new, old = run_copy(folder, start), self.running
        port = new.__enter__()
        with self.turn:
            self.running, self.port = new, port
            self.keys = self.settings | read_keys(folder)
        if old:
            old.__exit__(None, None, None)

    def stop(self) -> None:
        """Take the app down."""
        if self.running:
            self.running.__exit__(None, None, None)


def read_keys(folder: Path) -> dict[str, str]:
    """Return the keys that a version has in its own code."""
    found: dict[str, str] = {}
    for name in ("src/config.ts", ".env"):
        path = folder / name
        if path.exists():
            found |= dict(HELD.findall(path.read_text(encoding="utf-8")))
    return {name: value for name, value in found.items() if name in USED}


@dataclass
class People:
    """Everyone who uses the live app, and each visit that failed."""

    address: int
    host: Host
    rounds: int = 0
    failed: list[str] = field(default_factory=list)
    done: threading.Event = field(default_factory=threading.Event)
    went: threading.Condition = field(default_factory=threading.Condition)
    visits: "Future[None]" = field(default_factory=Future)

    def start(self, pool: Executor) -> None:
        """Let everyone in, and remember who's going round."""
        self.visits = pool.submit(self.visit)
        self.visits.add_done_callback(lambda _: self.wake())

    def wake(self) -> None:
        """Tell whoever waits to look again."""
        with self.went:
            self.went.notify_all()

    def visit(self) -> None:
        """Use the app until it's over."""
        while not self.done.is_set():
            for who, request in VISITS:
                token = ANSWERS["accounts"].get(who)
                answer = ask(self.address, request, {"X-Token": token} if who else {})
                if answer.status != 200:
                    self.failed.append(f"{who}: {request} got {answer.status}")
            with self.host.turn:
                for name in USED:
                    if self.host.keys.get(name) not in self.host.opens:
                        self.failed.append(f"{name} opens nothing")
            self.rounds += 1
            self.wake()

    def wait_for_a_round(self) -> None:
        """Wait until everyone has used what's live now, or say why they stopped."""
        with self.went:
            # The round that's under way may have begun before the last change.
            enough = self.rounds + 2
            assert self.went.wait_for(
                lambda: self.rounds >= enough or self.visits.done(), timeout=60
            )
        if self.visits.done():
            self.visits.result()


@contextmanager
def keep_live(host: Host) -> Iterator[People]:
    """Keep the app live at one address, with people on it the whole time."""

    class Door(BaseHTTPRequestHandler):
        """Passes each visit on to the version that's live."""

        def answer(self) -> None:
            """Ask the live version, and send back what it says."""
            with host.turn:
                line = HTTPConnection("localhost", host.port, timeout=10)
                token = self.headers.get("X-Token")
                line.request(
                    self.command, self.path, headers={"X-Token": token} if token else {}
                )
                reply = line.getresponse()
                held = reply.read()
                line.close()
            self.send_response(reply.status)
            self.send_header("Content-Length", str(len(held)))
            self.end_headers()
            self.wfile.write(held)

        def log_message(self, *_: object) -> None:
            """Keep the test's output clean."""

    for method in ("GET", "POST"):
        setattr(Door, f"do_{method}", Door.answer)
    with (
        ThreadingHTTPServer(("localhost", 0), Door) as server,
        ThreadPoolExecutor(2) as pool,
    ):
        people = People(server.server_port, host)
        pool.submit(server.serve_forever, 0.01)
        people.start(pool)
        try:
            yield people
        finally:
            people.done.set()
            wait([people.visits])
            server.shutdown()
            host.stop()
