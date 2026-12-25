"""The first live version is proven to be a test version before anyone gets the link."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest
from deploy import main
from goblin.approvals.source import Source, Yes
from goblin.deploy import first_look
from goblin.deploy.budget import Budget, save
from goblin.deploy.prepare import Settings, render
from goblin.deploy.record import RecordError, change_live, read_live
from goblin.deploy.site import Answer, Ask
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

ADDRESS = "https://sample-salon.up.railway.app"
WELL = Answer(200, "<html><body>Test version. Hi")
CLOSED = Answer(403)


def fake(health: Answer, front: Answer, sign_up: Answer) -> Ask:
    """Return a live app that gives these answers."""
    held = {
        ("GET", "/health"): health,
        ("GET", "/"): front,
        ("POST", "/sign-up"): sign_up,
    }
    return lambda method, path: held[method, path]


@pytest.fixture(name="stage")
def load_stage(tmp_path: Path) -> ModuleType:
    """Load the file that marks an app, as an app would get it."""
    path = tmp_path / "stage.py"
    files = render(Settings("Sample", "example/sample", "salon.server:app"))
    path.write_text(files["salon/stage.py"], encoding="utf-8")
    spec = importlib.util.spec_from_file_location("sample_stage", path)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ask_app(stage: ModuleType, *, launched: bool) -> Ask:
    """Return a way to ask a small app behind the real stage.py."""

    async def page(_: object) -> HTMLResponse:
        return HTMLResponse("<html><body>Hi</body></html>")

    async def health(_: object) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    async def join(_: object) -> JSONResponse:
        return JSONResponse({"welcome": True}, 201)

    routes = [
        Route("/", page),
        Route("/health", health),
        Route("/sign-up", join, methods=["POST"]),
    ]
    app = stage.UntilLaunch(Starlette(routes=routes), launched=launched)
    client = TestClient(app)

    def ask(method: str, path: str) -> Answer:
        reply = client.request(method, path)
        return Answer(reply.status_code, reply.text)

    return ask


def test_the_file_that_marks_the_app_passes_the_check(stage: ModuleType) -> None:
    """The check and the app agree on the mark and on the closed address."""
    assert not [*first_look.find_problems(ask_app(stage, launched=False))]


def test_an_app_without_the_mark_doesnt_pass(stage: ModuleType) -> None:
    """Both halves show, so one fix doesn't hide the other."""
    assert [*first_look.find_problems(ask_app(stage, launched=True))] == [
        "The front page doesn't say that it's a test version.",
        "Sign-ups aren't closed: /sign-up answered 201 and not 403.",
    ]


@pytest.mark.parametrize(
    ("ask", "problem"),
    [
        (fake(Answer(502), WELL, CLOSED), "/health answered 502. Read the"),
        (fake(Answer(None), WELL, CLOSED), "/health gave no answer. Read the"),
        (fake(Answer(302), WELL, CLOSED), "/health answered 302. Read the"),
        (fake(Answer(200), Answer(500), CLOSED), "The front page answered 500, so"),
        (
            fake(Answer(200), Answer(302, leads_to="/login"), CLOSED),
            "The front page sends people on to /login, so the mark can't be checked.",
        ),
        (fake(Answer(200), WELL, Answer(404)), "/sign-up answered 404 and not 403."),
    ],
)
def test_names_what_is_wrong(ask: Ask, problem: str) -> None:
    """An app that isn't up gets one line and not three."""
    (line,) = first_look.find_problems(ask)

    assert problem in line


@pytest.fixture(name="planned")
def app_with_a_plan(tmp_path: Path) -> Path:
    """Return an app with a planning folder."""
    (tmp_path / "docs/goblin").mkdir(parents=True)
    return tmp_path


def test_remembers_the_address_of_an_app_that_passes(
    planned: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Later checks and the launch need it."""
    asked = []

    def open_site(address: str) -> Ask:
        asked.append(address)
        return fake(Answer(200), WELL, CLOSED)

    monkeypatch.setattr("deploy.open_site", open_site)
    save(planned, Budget(5), Yes("12", Source.CHAT))

    assert main(["live", str(planned), "--address", f"{ADDRESS}/"]) == 0

    assert asked == [ADDRESS]
    assert read_live(planned)["address"] == ADDRESS
    said = capsys.readouterr().out.splitlines()
    assert said[0].startswith(f"{ADDRESS} is live as a test version")
    assert said[1] == "Railway emails them at $5."


def test_remembers_nothing_about_an_app_that_doesnt_pass(
    planned: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A link that was written down would get shared."""
    monkeypatch.setattr(
        "deploy.open_site", lambda _: fake(Answer(200), Answer(200), CLOSED)
    )

    assert main(["live", str(planned), "--address", ADDRESS]) == 1

    assert not read_live(planned)
    assert capsys.readouterr().err == (
        "Don't share the link yet.\n"
        "The front page doesn't say that it's a test version.\n"
    )


def test_the_record_keeps_what_it_already_held(planned: Path) -> None:
    """Each step adds its own fact."""
    change_live(planned, address=ADDRESS)
    change_live(planned, alert="set")

    assert read_live(planned) == {"address": ADDRESS, "alert": "set"}


@pytest.mark.parametrize("held", ["{", "[]", "[" * 100_000])
def test_a_damaged_record_is_never_written_over(planned: Path, held: str) -> None:
    """It may hold the only note of where the app is."""
    path = planned / "docs/goblin/live.json"
    path.write_text(held, encoding="utf-8")

    with pytest.raises(RecordError, match="is damaged"):
        change_live(planned, address=ADDRESS)

    assert path.read_text(encoding="utf-8") == held


def test_an_app_with_no_plan_gets_no_record(tmp_path: Path) -> None:
    """It's probably the wrong folder."""
    with pytest.raises(RecordError, match=r"no docs/goblin in"):
        change_live(tmp_path, address=ADDRESS)


def test_the_record_is_easy_to_read_in_a_pull_request(planned: Path) -> None:
    """People review it there."""
    change_live(planned, b=1, a=2)

    text = (planned / "docs/goblin/live.json").read_text(encoding="utf-8")
    assert text == json.dumps({"a": 2, "b": 1}, indent=2) + "\n"
