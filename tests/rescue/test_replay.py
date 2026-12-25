"""A copy of the app starts with nothing real in reach, and is always stopped."""

import json
import socket
import time
from pathlib import Path

import pytest
from goblin.rescue.repair import replay
from goblin.rescue.repair.replay import (
    PORTS,
    CopyError,
    Start,
    ask,
    hold_port,
    run_copy,
)

# The first port that a system gives to a program that asks for any.
LINUX_HANDS_OUT, OTHERS_HAND_OUT = 32768, 49152
RUN = ("python3", "app.py", "{port}")


@pytest.fixture(name="small")
def build_small(tmp_path: Path) -> Path:
    """Return a folder with the small app in it."""
    code = Path(__file__).with_name("small_app.py").read_bytes()
    (tmp_path / "app.py").write_bytes(code)
    return tmp_path


def is_gone(port: int) -> bool:
    """Say whether nothing listens on a port, once the system has tidied up."""
    for _ in range(200):
        with socket.socket() as line:
            if line.connect_ex(("127.0.0.1", port)):
                return True
        time.sleep(0.01)
    return False


def test_the_copy_gets_the_settings_it_was_given_and_no_other(
    small: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real key in this computer's settings would open something real."""
    monkeypatch.setenv("REAL_KEY", "opens-something")

    with run_copy(small, Start(RUN, {"SHOP": "made-up"})) as port:
        names = ask(port, "GET /names", {}).data

    assert {"PATH", "SHOP"} <= {*names}
    assert "REAL_KEY" not in names


def test_everything_that_the_command_started_is_stopped(small: Path) -> None:
    """A copy that lives on would answer in place of the next one."""
    with run_copy(small, Start(("sh", "-c", "python3 app.py {port} & wait"))) as port:
        assert ask(port, "GET /one", {}).data == 1

    assert is_gone(port)


def test_a_port_can_be_fixed(small: Path) -> None:
    """Some apps can't be told where to listen."""
    with (
        hold_port(None) as free,
        run_copy(small, Start(("python3", "app.py", str(free)), port=free)) as found,
    ):
        assert found == free


def test_a_copy_gets_a_port_that_no_system_hands_out(small: Path) -> None:
    """Another program could be given it, and answer in the copy's place."""
    with run_copy(small, Start(RUN)) as port:
        assert port in PORTS

    assert max(PORTS) < min(LINUX_HANDS_OUT, OTHERS_HAND_OUT)


def test_a_port_that_is_held_is_passed_by(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Nothing listens there yet, and each one has to know that it's taken."""
    with hold_port(None) as one, hold_port(None) as two:
        assert one != two

        monkeypatch.setattr(replay, "PORTS", (one, two))
        with (
            pytest.raises(CopyError, match=r"^No port is free for a copy of the app\."),
            hold_port(None),
        ):
            pytest.fail("it got one")


def test_another_app_on_the_port_isnt_taken_for_the_copy(small: Path) -> None:
    """The checks would pass on the wrong app."""
    with (
        run_copy(small, Start(RUN)) as port,
        pytest.raises(CopyError, match=f"Something else is using port {port}"),
        run_copy(small, Start(RUN, port=port)),
    ):
        pytest.fail("it started")


def test_a_copy_that_stops_says_its_last_words(small: Path) -> None:
    """They say what's missing."""
    start = Start(("python3", "-c", "raise SystemExit('no \x1b[31mdatabase')"))

    with pytest.raises(CopyError) as stopped, run_copy(small, start):
        pytest.fail("it started")

    assert str(stopped.value) == (
        "The copy of the app stopped before it answered.\nno [31mdatabase\n".strip()
    )


def test_a_copy_that_never_answers_is_given_up(
    small: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Waiting forever would look like work."""
    monkeypatch.setattr(replay, "LOOKS", 2)
    monkeypatch.setattr(replay, "PAUSE", 0)
    start = Start(("python3", "-c", "import time; time.sleep(60)"))

    with (
        pytest.raises(CopyError, match=r"never answered on port \d+\.$"),
        run_copy(small, start),
    ):
        pytest.fail("it answered")


@pytest.mark.parametrize(
    "held",
    [
        "{",
        "[]",
        "{}",
        '{"start": {"run": ["true"]}, "accounts": {}, "visits": [{"who": "a member"}]}',
        '{"start": {"run": ["true"]}, "accounts": {}, "visits": [{"who": "a member", '
        '"request": "GET /", "gets": "nothing"}]}',
        '{"start": null, "visits": []}',
    ],
)
def test_a_damaged_record_is_named(
    small: Path,
    held: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """It isn't the app's fault."""
    put_record(small, held, monkeypatch)

    assert replay.main() == 1
    assert capsys.readouterr().err.startswith("behavior.json is damaged.")


def test_the_script_says_what_changed(
    small: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """It runs in the app's own checks, where nobody has the plugin."""
    visit = {"who": "a stranger", "request": "GET /one"}
    right = visit | {"gets": {"status": 200, "data": 1}}
    record = {"start": {"run": RUN}, "visits": [right]}
    put_record(small, json.dumps(record), monkeypatch)
    assert replay.main() == 0
    assert capsys.readouterr().out == "All 1 visits went as they did before.\n"

    record["visits"] = [visit | {"gets": "nothing"}, right]
    put_record(small, json.dumps(record), monkeypatch)
    assert replay.main() == 1
    assert capsys.readouterr().out == (
        "The app does something else than before:\n"
        "- a stranger: GET /one got something, and this person isn't meant to.\n"
    )


def put_record(app: Path, text: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put a record into an app, with the script beside it."""
    folder = app / "tests" / "behavior"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "behavior.json").write_text(text, encoding="utf-8")
    monkeypatch.setattr(replay, "__file__", str(folder / "check_behavior.py"))
