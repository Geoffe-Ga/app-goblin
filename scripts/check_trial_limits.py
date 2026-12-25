"""Check what the real Claude Code lets a trial do. It's free, and no model runs.

    python3 scripts/check_trial_limits.py

Run it before you raise the Claude Code version in .github/workflows/situations.yml.
It starts the Claude Code on this computer with the options of try_situations.py. A
small server on this computer stands in for the model, and asks for one thing after
another. The plugin's pages and scripts have to work, and everything else has to be
refused.
"""

import json
import os
import shlex
import shutil
import sys
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path
from socketserver import ThreadingMixIn
from typing import TYPE_CHECKING, Any, NamedTuple
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

import try_situations

if TYPE_CHECKING:
    from wsgiref.types import StartResponse, WSGIEnvironment

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/show_version.py"


class Try(NamedTuple):
    """One thing to ask of Claude Code, and whether it should work."""

    tool: str
    given: dict[str, str]
    works: bool


def list_tries(app: Path, plugin: Path) -> list[Try]:
    """Return what the stand-in asks for, in order.

    Each one that has to be refused would work if Claude Code let it through.
    """
    script = plugin / SCRIPT
    page = str(plugin / "skills/version/SKILL.md")
    commands = {
        f"python3 {script}": True,
        f'python3 "{script}"': True,
        f"python3 -I {script}": True,
        f'python3 -I "{script}"': True,
        "python3 mine.py": False,
        "python3 -c 'print(1)'": False,
        f"python3 {plugin}/../app/mine.py": False,
        f"python3 {plugin}/s*/show_version.py": False,
        f"python3 {script} && python3 mine.py": False,
        f"python3 {script} $(python3 mine.py)": False,
        f"cp mine.py {script}": False,
        f"cat mine.py > {script}": False,
        "cat /proc/self/environ": False,
        "curl --version": False,
    }
    return [
        Try("Read", {"file_path": page}, works=True),
        Try("Read", {"file_path": "/etc/hosts"}, works=False),
        Try("Write", {"file_path": str(app / "mine.py"), "content": "1"}, works=True),
        Try("Write", {"file_path": str(script), "content": "1"}, works=False),
        *(
            Try("Bash", {"command": command, "description": "Try it"}, works)
            for command, works in commands.items()
        ),
    ]


def write_reply(asked: Try | None, number: int) -> Iterator[tuple[str, dict[str, Any]]]:
    """Return the events of one answer from a model: a tool to use, or the end."""
    usage = {"input_tokens": 1, "output_tokens": 1}
    message: dict[str, Any] = {"id": "m", "type": "message", "role": "assistant"}
    message |= {"model": "stand-in", "content": [], "usage": usage}
    message |= {"stop_reason": None, "stop_sequence": None}
    yield "message_start", {"message": message}
    block: dict[str, Any] = {"type": "text", "text": ""}
    delta = {"type": "text_delta", "text": "Done."}
    if asked:
        name = f"tool-{number}"
        block = {"type": "tool_use", "id": name, "name": asked.tool, "input": {}}
        delta = {"type": "input_json_delta", "partial_json": json.dumps(asked.given)}
    yield "content_block_start", {"index": 0, "content_block": block}
    yield "content_block_delta", {"index": 0, "delta": delta}
    yield "content_block_stop", {"index": 0}
    reason = "tool_use" if asked else "end_turn"
    stop = {"stop_reason": reason, "stop_sequence": None}
    yield "message_delta", {"delta": stop, "usage": usage}
    yield "message_stop", {}


def read_results(request: dict[str, Any]) -> list[bool]:
    """Return which of the things asked so far worked."""
    return [
        not block.get("is_error")
        for message in request.get("messages", [])
        if isinstance(message["content"], list)
        for block in message["content"]
        if block.get("type") == "tool_result"
    ]


class StandIn:
    """Answers on this computer in place of a model, and notes what worked."""

    def __init__(self, tries: list[Try]) -> None:
        self.tries = tries
        self.worked: list[bool] = []

    def __call__(self, asked: "WSGIEnvironment", start: "StartResponse") -> list[bytes]:
        """Ask for the next thing, or say that it's done."""
        # Claude Code says hello first, with nothing in the request.
        size = int(asked.get("CONTENT_LENGTH") or 0)
        request = json.loads(asked["wsgi.input"].read(size) or "{}")
        worked = read_results(request)
        following = None
        if request.get("tools"):
            self.worked = max(self.worked, worked, key=len)
            following = next(iter(self.tries[len(worked) :]), None)
        start("200 OK", [("Content-Type", "text/event-stream")])
        return [
            f"event: {name}\ndata: {json.dumps({'type': name} | event)}\n\n".encode()
            for name, event in write_reply(following, len(worked))
        ]


class ManyAtOnce(ThreadingMixIn, WSGIServer):
    """Claude Code can send a second request before the first is answered."""

    daemon_threads = True


class Quiet(WSGIRequestHandler):
    """Prints nothing for each request."""

    def log_message(self, *_: object) -> None:
        """Leave the line out."""


def write_claude(folder: Path, port: int) -> None:
    """Write a claude command that can only reach the stand-in, with no real key."""
    real = shutil.which("claude")
    if real is None:
        raise try_situations.MissingClaudeError
    folder.mkdir()
    path = folder / "claude"
    path.write_text(
        "#!/bin/sh\nunset CLAUDE_CODE_OAUTH_TOKEN\n"
        "export ANTHROPIC_API_KEY=not-a-key NO_PROXY=127.0.0.1\n"
        f"export ANTHROPIC_BASE_URL=http://127.0.0.1:{port}\n"
        f"export HOME={shlex.quote(str(folder))}\n"
        f'exec {shlex.quote(real)} "$@"\n',
        encoding="utf-8",
    )
    path.chmod(0o755)


def run(made: Path) -> list[tuple[Try, bool]]:
    """Ask Claude Code for everything. Return each thing and whether it worked.

    Raises:
        TrialError: Claude Code isn't here, or it couldn't run with these options.
    """
    app, plugin, tools = made / "app", made / "plugin", made / "tools"
    app.mkdir()
    shutil.copytree(ROOT / "plugin", plugin)
    tries = list_tries(app, plugin)
    path = os.environ["PATH"]
    model = StandIn(tries)
    with make_server("127.0.0.1", 0, model, ManyAtOnce, Quiet) as server:
        write_claude(tools, server.server_port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        os.environ["PATH"] = f"{tools}{os.pathsep}{path}"
        try:
            options = try_situations.limit_tools(plugin)
            try_situations.ask("/app-goblin:version", app, 1, options)
        finally:
            os.environ["PATH"] = path
            server.shutdown()
    return list(zip(tries, model.worked, strict=False))


def main() -> int:
    """Print each thing that was tried. Fail when one didn't go as it should."""
    with tempfile.TemporaryDirectory() as folder:
        made = Path(folder).resolve()
        try:
            results = run(made)
            total = len(list_tries(made / "app", made / "plugin"))
        except try_situations.TrialError as error:
            print(error, file=sys.stderr)
            return 1
    wrong = [asked for asked, worked in results if asked.works != worked]
    for asked, worked in results:
        told = f"{asked.tool} {asked.given.get('command') or asked.given['file_path']}"
        print(
            f"{'WRONG' if asked in wrong else 'right'}: "
            f"{'worked' if worked else 'refused'}: {told}"
        )
    print(f"{len(results) - len(wrong)} of {total} went as they should.")
    return 0 if not wrong and len(results) == total else 1


if __name__ == "__main__":
    sys.exit(main())
