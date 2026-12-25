"""Check that this app still does what it did when its visits were written down.

    python3 tests/behavior/check_behavior.py

It starts a copy of the app with made-up data, repeats each visit in behavior.json
and says what's different. App Goblin wrote both files. This one needs only Python.
Exit codes: 0 nothing changed, 1 something did, or the copy didn't start.
"""

import json
import os
import signal
import socket
import subprocess  # nosec B404 - starts the app that these checks belong to
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from functools import partial
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any

HOST = "localhost"
STRANGER = "a stranger"
RECORD = "behavior.json"
# What stands where an answer is different each time, like the time of day.
CHANGES = "(changes every time)"
# The app says no, sends people to sign in, or says there's nothing there.
TURNED_AWAY = frozenset({301, 302, 303, 307, 308, 401, 403, 404})
PORT_MARK = "{port}"
# Linux, macOS and Windows don't hand these out by themselves, unless someone changed
# that. Any other port could be given to another program before the copy listens there,
# and that one would answer in its place.
PORTS = range(20000, 32768)
NOTHING = "nothing"
# The copy gets a minute to start, and one look for each pause.
LOOKS = 3000
PAUSE = 0.02
TIMEOUT_SECONDS = 10
BIGGEST = 1_000_000
LAST_WORDS = 1000

DAMAGED = "behavior.json is damaged. Put back its last good version from git."
TAKEN = "Something else is using port {}. Stop it, and try again."
NONE_FREE = "No port is free for a copy of the app. Stop what you don't need."
SILENT = "The copy of the app never answered on port {}."
STOPPED = "The copy of the app stopped before it answered."


class CopyError(Exception):
    """The copy of the app can't be tried. The message says why."""


@dataclass(frozen=True)
class Start:
    """How to start a copy of the app, with nobody's real data behind it."""

    run: tuple[str, ...]
    settings: Mapping[str, str] = field(default_factory=dict)
    # An app that can't be told where to listen always has the same port.
    port: int | None = None


@dataclass(frozen=True)
class Answer:
    """What the app sent back: a status, and data where it sent data."""

    status: int | None
    data: Any = None
    # A page, a picture or anything else that isn't data.
    other: bool = False


@contextmanager
def run_copy(app: Path, start: Start) -> Iterator[int]:
    """Start a copy of the app, return its port, and stop all of it afterwards.

    Raises:
        CopyError: It didn't start, or something else is in its place.
    """
    with watch_copy(app, start) as (port, _):
        yield port


@contextmanager
def watch_copy(
    app: Path, start: Start
) -> Iterator[tuple[int, Callable[[float], bool]]]:
    """Do the same, and return a way to ask whether the copy is still up.

    That takes a number of seconds. A copy that's going down gets that long to be gone.

    Raises:
        CopyError: It didn't start, or something else is in its place.
    """
    # Nothing else from this computer's settings reaches the copy.
    kept = {name: os.environ[name] for name in ("PATH", "HOME") if name in os.environ}
    with hold_port(start.port) as port, TemporaryFile() as output:
        said = {name: _fill(value, port) for name, value in start.settings.items()}
        # A group of its own, so that what the command starts is stopped with it.
        copy = subprocess.Popen(  # nosec B603 - the app's own command, with no shell
            [_fill(word, port) for word in start.run],
            cwd=app,
            env=kept | said,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            _wait_for(copy, port, output)
            yield port, partial(_is_up, copy, port)
        finally:
            # It may have stopped by itself, with nothing left to stop.
            with suppress(ProcessLookupError):
                os.killpg(copy.pid, signal.SIGKILL)
            copy.wait()


def _is_up(copy: "subprocess.Popen[bytes]", port: int, seconds: float) -> bool:
    """Say whether a copy still runs and listens after this many seconds."""
    with suppress(subprocess.TimeoutExpired):
        copy.wait(seconds)
        return False
    return _is_open(port)


def ask(port: int, request: str, headers: Mapping[str, str]) -> Answer:
    """Send one request, like GET /api/bookings/1, and return what came back."""
    method, path, *rest = request.split(" ", 2)
    body = rest[0].encode() if rest else None
    if body:
        headers = {"Content-Type": "application/json", **headers}
    connection = HTTPConnection(HOST, port, timeout=TIMEOUT_SECONDS)
    try:
        connection.request(method, path, body, dict(headers))
        reply = connection.getresponse()
        held = reply.read(BIGGEST)
    except (OSError, HTTPException):
        return Answer(None)
    finally:
        connection.close()
    return _read_answer(reply.status, held)


def _read_answer(status: int, held: bytes) -> Answer:
    """Tell data from a page, and both from an empty answer."""
    if not held.strip():
        return Answer(status)
    try:
        return Answer(status, json.loads(held))
    except (ValueError, RecursionError):
        return Answer(status, other=True)


def gets_nothing(request: str, answer: Answer) -> bool:
    """Say whether someone was kept out, or was let in with nothing to see."""
    if answer.status in TURNED_AWAY:
        return True
    reads = request.startswith("GET ")
    return reads and went_well(answer) and not answer.other and _is_empty(answer.data)


def went_well(answer: Answer) -> bool:
    """Say whether the app did what it was asked."""
    return answer.status is not None and 200 <= answer.status < 300


def find_changes(app: Path, record: Mapping[str, Any]) -> Iterator[str]:
    """Repeat every visit on a fresh copy, and say what's different now.

    Raises:
        CopyError: The copy didn't start, or the record can't be read.
    """
    try:
        held = record["start"]
        start = Start(tuple(held["run"]), held.get("settings", {}), held.get("port"))
        visits = [(v["who"], v["request"], v["gets"]) for v in record["visits"]]
        people = {who: headers_of(record, who) for who, _, _ in visits}
    except (KeyError, TypeError, AttributeError) as error:
        raise CopyError(DAMAGED) from error
    with run_copy(app, start) as port:
        for who, request, gets in visits:
            now = ask(port, request, people[who])
            if problem := compare(request, gets, now):
                yield f"{who}: {request} {problem}"


def headers_of(record: Mapping[str, Any], who: str) -> dict[str, str]:
    """Return what signs a made-up person in."""
    own = {} if who == STRANGER else record["accounts"][who]
    return {**record.get("everyone", {}), **own}


def compare(request: str, gets: Any, now: Answer) -> str | None:
    """Say how an answer differs from the one that was written down."""
    if gets == NOTHING:
        if gets_nothing(request, now):
            return None
        if now.status is None or now.status >= 500:
            return f"{_describe(now)}, and it used to say no."
        return "got something, and this person isn't meant to."
    if now.status != gets["status"]:
        return f"{_describe(now)}, and it used to answer {gets['status']}."
    if now.other != gets.get("other", False):
        return "answered with another kind of thing than before."
    place = _find_difference(gets.get("data"), now.data)
    return None if place is None else f"has something else in it now, at {place}."


def list_parts(data: Any, place: str = "") -> Iterator[tuple[str, Any]]:
    """Name every place in an answer, with what's there or how much it holds."""
    if isinstance(data, dict):
        yield place, (dict,)
        for name, held in data.items():
            yield from list_parts(held, f"{place} {name}".strip())
    elif isinstance(data, list):
        yield place, (list, len(data))
        for number, held in enumerate(data, 1):
            yield from list_parts(held, f"{place} row {number}".strip())
    else:
        # Python takes true for a 1, and an app that swaps them has changed.
        yield place, data if data == CHANGES else (type(data), data)


def _find_difference(before: Any, now: Any) -> str | None:
    """Name the first place where two answers differ, or return None."""
    was, is_now = dict(list_parts(before)), dict(list_parts(now))
    for place in was | is_now:
        if place not in is_now or was.get(place) not in (CHANGES, is_now[place]):
            return place or "the top"
    return None


def _describe(answer: Answer) -> str:
    """Say what came back, in the middle of a sentence."""
    return f"answered {answer.status}" if answer.status else "gave no answer"


def _is_empty(data: Any) -> bool:
    """Say whether an answer has no row in it, whatever the app wraps rows in."""
    if isinstance(data, dict):
        return all(map(_is_empty, data.values()))
    return not data


def _fill(text: str, port: int) -> str:
    """Put the port where a setting or a command asks for it."""
    return text.replace(PORT_MARK, str(port))


@contextmanager
def hold_port(fixed: int | None) -> Iterator[int]:
    """Return a port that nothing uses, and keep other copies away from it.

    Raises:
        CopyError: Something else uses the one that the app needs, or all of them.
    """
    if fixed is not None:
        if _is_open(fixed):
            raise CopyError(TAKEN.format(fixed))
        yield fixed
        return
    for port in PORTS:
        # The copy listens with TCP. The same number with UDP is the sign for other
        # copies that it's taken, and it goes away with this program, however that ends.
        with socket.socket(type=socket.SOCK_DGRAM) as sign, socket.socket() as line:
            if _can_bind(sign, port) and _can_bind(line, port) and not _is_open(port):
                line.close()
                yield port
                return
    raise CopyError(NONE_FREE)


def _can_bind(line: socket.socket, port: int) -> bool:
    """Take a port for a socket, or say that it can't be had."""
    try:
        line.bind(("127.0.0.1", port))
    except OSError:
        return False
    return True


def _is_open(port: int) -> bool:
    """Say whether something listens on a port of this computer."""
    try:
        socket.create_connection((HOST, port), TIMEOUT_SECONDS).close()
    except OSError:
        return False
    return True


def _wait_for(copy: "subprocess.Popen[bytes]", port: int, output: Any) -> None:
    """Wait until the copy listens.

    Raises:
        CopyError: It never does. The end of what it printed says why.
    """
    problem = SILENT.format(port)
    for _ in range(LOOKS):
        if copy.poll() is not None:
            problem = STOPPED
            break
        if _is_open(port):
            return
        time.sleep(PAUSE)
    raise CopyError(f"{problem}\n{_last_words(output)}".strip())


def _last_words(output: Any) -> str:
    """Return the end of what the copy printed, without what can't be seen."""
    output.seek(0)
    text = output.read().decode("utf-8", errors="replace")[-LAST_WORDS:]
    return "".join(each for each in text if each.isprintable() or each == "\n")


def main() -> int:
    """Say whether the app still does what it did."""
    here = Path(__file__).resolve()
    try:
        record = json.loads(here.with_name(RECORD).read_bytes())
        changes = list(find_changes(here.parents[2], record))
    except (CopyError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    except ValueError:
        print(DAMAGED, file=sys.stderr)
        return 1
    if changes:
        print("The app does something else than before:", *changes, sep="\n- ")
        return 1
    print(f"All {len(record['visits'])} visits went as they did before.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
