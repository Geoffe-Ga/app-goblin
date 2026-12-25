"""The server counts calls, and nothing in the file can say who made them."""

import asyncio
import logging
import sqlite3
import threading
from collections.abc import Callable
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from starlette.testclient import TestClient

from app_goblin import __version__, counts, server
from app_goblin.counts import KEEP, NO_FILE, NOT_SAVED, Counts, main, read_counts, today
from app_goblin.limits import CALLS_A_MINUTE
from tests.server.test_server import CALL, call_with, stopped_clock

DAY = date(2026, 1, 2)
TOOLS = frozenset({"current_version", "next_step"})
ADDRESS = "192.0.2.77"
PRIVATE = "my_secret_app"


@pytest.fixture(name="file")
def name_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Turn counting on, in a folder of its own."""
    file = tmp_path / "counts" / "calls.db"
    file.parent.mkdir()
    monkeypatch.setenv(counts.COUNTS_FILE, str(file))
    return file


def send(http: TestClient, name: Any, arguments: dict[str, Any]) -> None:
    """Call a tool the way a stranger would, with a header that names them."""
    params = {"name": name, "arguments": arguments}
    headers = {"accept": "application/json", "user-agent": PRIVATE}
    http.post("/mcp", json=CALL | {"params": params}, headers=headers)


def counting(file: Path, day: Callable[[], date] = lambda: DAY) -> Counts:
    """Count calls on a day that a test picks."""
    return Counts(file, TOOLS, "1.2.3", day)


def test_each_call_adds_one_to_its_tool_that_day(file: Path) -> None:
    """Another tool, another version and another day each have a line of their own."""
    day = [DAY]
    held = counting(file, lambda: day[0])
    for tool in ("next_step", "current_version", "next_step"):
        held.add(tool)
    day[0] += timedelta(days=1)
    held.add("next_step")
    Counts(file, TOOLS, "1.3.0", lambda: day[0]).add("next_step")

    assert read_counts(file) == [
        ("2026-01-02", "current_version", "1.2.3", 1),
        ("2026-01-02", "next_step", "1.2.3", 2),
        ("2026-01-03", "next_step", "1.2.3", 1),
        ("2026-01-03", "next_step", "1.3.0", 1),
    ]


def test_nothing_else_is_ever_saved(
    file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whoever calls and whatever they send, the file holds the same four things."""
    monkeypatch.setenv(server.BEHIND_EDGE, "1")
    with TestClient(server.create_app(), client=(ADDRESS, 50000)) as http:
        call_with(http, {"x-real-ip": ADDRESS, "user-agent": PRIVATE})
        send(http, "next_step", {"state": {}})
        send(http, "next_step", {"state": {PRIVATE: 1}})
        send(http, PRIVATE, {})
        send(http, [PRIVATE], {})
        send(http, "current_version'); DROP TABLE calls; --", {})

    with closing(sqlite3.connect(file)) as held:
        tables = held.execute("SELECT name FROM sqlite_master").fetchall()
        columns = held.execute("SELECT name, type FROM pragma_table_info('calls')")
        assert tables == [("calls",)]
        assert columns.fetchall() == [
            ("tool", "TEXT"),
            ("version", "TEXT"),
            ("day", "TEXT"),
            ("number", "INTEGER"),
        ]
    lines = read_counts(file)
    assert [(tool, version, number) for _, tool, version, number in lines] == [
        ("current_version", __version__, 1),
        ("next_step", __version__, 2),
    ]
    assert all(date.fromisoformat(day) for day, *_ in lines)
    assert [path.name for path in file.parent.iterdir()] == [file.name]
    stored = file.read_bytes()
    assert PRIVATE.encode() not in stored
    assert ADDRESS.encode() not in stored


def test_a_day_is_forgotten_after_a_year(file: Path) -> None:
    """The next call takes the old lines away."""
    day = [DAY]
    held = counting(file, lambda: day[0])
    for later in (0, 1, 366):
        day[0] = DAY + timedelta(days=later)
        held.add("next_step")

    assert [day for day, *_ in read_counts(file)] == ["2026-01-03", "2027-01-03"]


def test_nothing_is_counted_unless_the_owner_turns_it_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without a file to count in, the server keeps what it always kept: nothing."""
    monkeypatch.delenv(counts.COUNTS_FILE, raising=False)
    monkeypatch.chdir(tmp_path)

    with TestClient(server.create_app()) as http:
        assert call_with(http, {})["isError"] is False

    assert not [*tmp_path.iterdir()]
    assert main() == 1
    assert capsys.readouterr().err == f"{NO_FILE}\n"


def test_a_flood_is_not_counted(file: Path) -> None:
    """A call that's told to slow down costs no write."""
    with TestClient(server.create_app(clock=stopped_clock)) as http:
        for _ in range(CALLS_A_MINUTE + 3):
            call_with(http, {})

    assert [number for *_, number in read_counts(file)] == [CALLS_A_MINUTE]


def test_only_calls_of_a_tool_count(file: Path) -> None:
    """A list of the tools, or a look at the server's health, isn't a call."""
    with TestClient(server.create_app()) as http:
        http.get("/health")
        listing = CALL | {"method": "tools/list", "params": {}}
        http.post("/mcp", json=listing, headers={"accept": "application/json"})

    assert not file.exists()


def test_a_full_disk_does_not_stop_the_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The owner sees it in the log, without a word about the call."""
    monkeypatch.setenv(counts.COUNTS_FILE, str(tmp_path / "gone" / "calls.db"))
    caplog.set_level(logging.DEBUG, logger="app_goblin")

    with TestClient(server.create_app()) as http:
        assert call_with(http, {})["isError"] is False

    assert caplog.messages == [NOT_SAVED]


def test_the_log_says_once_that_the_file_is_gone(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A full page of the same words would bury everything else in the log."""
    file = tmp_path / "later" / "calls.db"
    held = counting(file)
    held.add("next_step")
    held.add("next_step")
    assert caplog.messages == [NOT_SAVED]

    file.parent.mkdir()
    held.add("next_step")
    assert [number for *_, number in read_counts(file)] == [1]
    file.unlink()
    file.parent.rmdir()
    held.add("next_step")

    assert caplog.messages == [NOT_SAVED, NOT_SAVED]


def test_a_call_counts_even_if_its_tool_fails(file: Path) -> None:
    """The number says how often a tool was asked, and not how often it could answer."""

    async def fail(_: object) -> dict[str, Any]:
        raise ValueError(PRIVATE)

    check = server.count_calls(counting(file))
    call = SimpleNamespace(method="tools/call", params={"name": "next_step"})

    with pytest.raises(ValueError, match=PRIVATE):
        asyncio.run(check(cast("Any", call), fail))
    assert read_counts(file) == [("2026-01-02", "next_step", "1.2.3", 1)]


def test_the_owner_can_read_the_counts(
    file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One line for each day and tool. Before the first call there's none."""
    assert main() == 0
    assert capsys.readouterr().out == ""
    counting(file).add("next_step")

    assert main() == 0
    assert capsys.readouterr().out == "2026-01-02 next_step 1.2.3 1\n"


def test_the_day_holds_no_time() -> None:
    """A time could tell two callers apart."""
    assert not isinstance(today(), datetime)


def test_a_slow_disk_holds_up_nobody_else() -> None:
    """The count waits in a thread of its own, so the server goes on answering."""
    others_ran = threading.Event()

    class SlowCounts(Counts):
        """Its disk is done only after somebody else was served."""

        def add(self, tool: object) -> None:
            """Wait for the others. On the server's own thread they never come."""
            assert others_ran.wait(timeout=10)

    async def answer(_: Any) -> dict[str, Any]:
        return {"tool": "answered"}

    async def serve() -> Any:
        check = server.count_calls(SlowCounts(Path("unused"), TOOLS, "1.2.3"))
        call = SimpleNamespace(method="tools/call", params={"name": "next_step"})
        slow = asyncio.ensure_future(check(cast("Any", call), answer))
        await asyncio.sleep(0)
        others_ran.set()
        return await slow

    assert asyncio.run(serve()) == {"tool": "answered"}


def test_a_call_in_another_shape_is_still_answered(file: Path) -> None:
    """If the library ever changes what it hands over, only the count is lost."""

    async def answer(_: object) -> dict[str, Any]:
        return {"answered": True}

    check = server.count_calls(Counts(file, TOOLS, "1.2.3"))
    call = SimpleNamespace(
        method="tools/call", params=SimpleNamespace(name="next_step")
    )

    assert asyncio.run(check(cast("Any", call), answer)) == {"answered": True}
    assert not file.exists()


def test_the_privacy_page_says_what_the_file_holds() -> None:
    """It names each part and how long a line stays, and it can't fall behind."""
    page = (Path(__file__).parents[2] / "docs" / "privacy.md").read_text("utf-8")

    assert "a tool, a version, a day and a number" in page
    assert f"{KEEP.days} days" in page
    for tool in TOOLS:
        assert f"`{tool}`" in page
