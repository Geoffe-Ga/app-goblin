"""Builds the half-built sample app in a folder of its own, and runs its backend.

The repo holds the app as templates, so it can't be installed, deployed or taken
for a leak. Its keys are made here, and none of them ever opened anything.
"""

import json
import os
import re
import runpy
import subprocess  # nosec B404 - runs git in a folder made for the test
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from typing import Any

import rescue_audit
import rescue_backup
from goblin.approvals.source import Source, Yes
from goblin.approvals.store import ask, record
from goblin.safety.registries import SILENT, NoAnswerError

HOME = Path(__file__).parent / "sample_app"
ANSWERS: dict[str, Any] = json.loads((HOME / "answers.json").read_text("utf-8"))
REPO = "https://github.com/kiln-club-example/kiln-club.git"
STAND_IN = re.compile(r"\{\{([\w-]*)\}\}")


def build_app(folder: Path) -> Path:
    """Build the app in an empty folder, with the history its owner left behind."""
    git(folder, "init", "--quiet", "--initial-branch=main")
    git(folder, "remote", "add", "origin", REPO)
    extra = fill_in(HOME / "removed", folder)
    fill_in(HOME / "app", folder)
    commit(folder, "First version")
    for path in extra:
        path.unlink()
    commit(folder, "Take out the writing helper")
    return folder


def fill_in(templates: Path, folder: Path) -> list[Path]:
    """Write each template as the file it stands for, and return those files."""
    written = []
    for template in sorted(templates.rglob("*.tmpl")):
        name = template.relative_to(templates).with_suffix("")
        path = folder / name.with_name(re.sub("^dot_", ".", name.name))
        path.parent.mkdir(parents=True, exist_ok=True)
        text = STAND_IN.sub(make_key, template.read_text(encoding="utf-8"))
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def make_key(stand_in: re.Match[str]) -> str:
    """Make a key that opens nothing, and is the same on every run."""
    start = stand_in[1]
    return start + sha256(f"kiln club {start}".encode()).hexdigest()[:40]


def commit(folder: Path, message: str) -> None:
    """Commit everything in the folder."""
    git(folder, "add", "--all")
    git(folder, "commit", "--quiet", f"--message={message}")


def git(folder: Path, *arguments: str) -> str:
    """Run git with no settings from this computer."""
    fixed = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    for who in ("AUTHOR", "COMMITTER"):
        fixed |= {
            f"GIT_{who}_NAME": "Kiln Club",
            f"GIT_{who}_EMAIL": "owner@kiln-club.example",
            f"GIT_{who}_DATE": "2026-01-01T00:00:00Z",
        }
    return subprocess.run(  # nosec B603 B607 - fixed command, test-only input
        ["git", *arguments],
        cwd=folder,
        env=fixed,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


class Backend:
    """The app's running backend, which only this computer can reach."""

    def __init__(self, port: int) -> None:
        """Remember where it listens."""
        self.port = port

    def ask(self, request: str, account: str | None = None) -> tuple[int, Any]:
        """Send a request like GET /api/bookings/1, as one of the test accounts."""
        method, path = request.split()
        headers = {"X-Token": ANSWERS["accounts"][account]} if account else {}
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request(method, path, headers=headers)
            answer = connection.getresponse()
            return answer.status, json.loads(answer.read())
        finally:
            connection.close()


def write_plan(**parts: Any) -> str:
    """Write the plan of what to try on the app, with how to start a copy of it."""
    accounts = ANSWERS["accounts"].items()
    settings = dict.fromkeys(("DATABASE_URL", "RESEND_API_KEY"), "none")
    plan = {
        "data": "made up",
        "accounts": {name: {"X-Token": token} for name, token in accounts},
        "tables": {t: f"GET /api/tables/{t}" for t in ANSWERS["parts"]["tables"]},
        "public": ["classes"],
        "records": {ANSWERS["missing_checks"][0]["request"]: "another member"},
        "admin": [
            ANSWERS["missing_checks"][1]["request"],
            *ANSWERS["fine"]["requests"],
        ],
        "start": {
            "run": ["python3", "server/main.py"],
            "settings": settings | {"PORT": "{port}"},
        },
        "visits": [
            {"a stranger": "GET /api/tables/classes"},
            {"a member": "GET /api/tables/bookings"},
            {"a member": "GET /api/bookings/1"},
            {"an admin": "GET /api/tables/members"},
        ],
    }
    return json.dumps(plan | parts)


def back_up(app: Path, waiting: Path) -> Path:
    """Make a whole backup of the sample app."""
    waiting.mkdir(exist_ok=True)
    data = []
    for table in ANSWERS["parts"]["tables"]:
        path = waiting / f"{table}.csv"
        path.write_text("id\n1\n", encoding="utf-8")
        data += ["--data", str(path)]
    target = waiting / "kiln.zip"
    assert not rescue_backup.main(
        ["make", "--app", str(app), *data, "--to", str(target)]
    )
    return target


def no_answer(_url: str, _body: object = None) -> Any:
    """Stand in for registries that can't be reached."""
    raise NoAnswerError(SILENT)


def list_leaks(app: Path, waiting: Path, *more: str) -> None:
    """Make the list of leaks. Without a running copy, it holds the keys alone."""
    options = ["--app", str(app), "--folder", str(waiting), *more]
    assert not rescue_audit.main(options, no_answer)


def say_yes(waiting: Path) -> str:
    """Say yes to the list of leaks, and return the message's id."""
    ask(waiting, "leaks", ["LEAKS.md"])
    record(waiting, "leaks", Yes("msg_1", Source.CHAT))
    return "msg_1"


# How a repair closes each planted door, by its number on the whole list: what the
# server's code says today, and what it says once the door is closed.
CLOSED = {
    2: (
        """return 200, rows("select id, name, phone, role from members")""",
        """if user and user["role"] == "admin":
                        return 200, rows("select id, name, phone, role from members")
                    return 401, {"error": "only an admin can see this"}""",
    ),
    3: (
        """return 200, rows("select * from messages")""",
        """if user is None:
                        return 401, {"error": "sign in first"}
                    own = "select * from messages where member_id = ?"
                    return 200, rows(own, user["id"])""",
    ),
    4: (
        """if user:
                    DB.execute("update classes set cancelled = 1""",
        """if user and user["role"] == "admin":
                    DB.execute("update classes set cancelled = 1""",
    ),
    5: (
        "if found:",
        """if found and found[0]["member_id"] == user["id"]:""",
    ),
}


def close_door(app: Path, number: int) -> None:
    """Change the server's code the way a repair would."""
    reword(app, "server/main.py", *CLOSED[number])


def reword(app: Path, name: str, before: str, after: str) -> None:
    """Change one place in an app's code."""
    path = app / name
    text = path.read_text(encoding="utf-8")
    assert text.count(before) == 1
    path.write_text(text.replace(before, after), encoding="utf-8")


@contextmanager
def run_backend(app: Path) -> Iterator[Backend]:
    """Run a built app's backend on this computer, with fresh data."""
    handler = runpy.run_path(str(app / "server" / "main.py"))["Handler"]
    with HTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            yield Backend(server.server_port)
        finally:
            server.shutdown()
            thread.join()
