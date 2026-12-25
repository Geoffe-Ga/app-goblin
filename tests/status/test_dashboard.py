"""Text always comes, and the page says the same in a way that anybody can read."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

import app_status
import dashboard
import pytest
from goblin.design.checks import NEEDED, contrast
from goblin.design.page import SHAPES, TEXT
from goblin.state.steps import STEPS
from goblin.status.board import TEMPLATE, say_notes, write_page

from tests.github.fake import Answer, FakeGitHub
from tests.state.apps import DECIDED
from tests.status.apps import DONE, LAUNCHED, OPEN, App, put_app, put_list, sign_in
from tests.status.page_reader import PageReader, read_colors

NOW = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)
STUCK = OPEN | {"labels": [{"name": "blocked"}]}
PLANNED = LAUNCHED | {"SPEC.md": "x"}
APPS = {
    "o/planning": App(DECIDED | {"SPEC.md": "x"}),
    "o/blocked": App(PLANNED, (DONE, STUCK, OPEN), ({"number": 9},)),
    "o/broken": App(PLANNED, (OPEN,), checks=("failure",)),
    "o/live": App(LAUNCHED, (DONE,)),
}
UNREADABLE = "o/unreadable"
EMPTY = {"summary": "No app.", "apps": [], "unreadable": []}
# What's drawn on what, by the names in the style sheet.
PAIRS = {
    TEXT: (
        ("words", "page"),
        ("words", "card"),
        ("quiet", "page"),
        ("quiet", "card"),
        ("alarm", "card"),
        ("on-mark", "mark"),
    ),
    SHAPES: (("edge", "card"), ("edge", "page"), ("done", "card"), ("words", "card")),
}


@pytest.fixture(name="github")
def put_apps(fake: FakeGitHub) -> FakeGitHub:
    """Put four apps where they can be read, and one where it can't."""
    for repo, app in APPS.items():
        put_app(fake, repo, app)
    fake.on("GET", f"/repos/{UNREADABLE}", Answer(403, {"message": "No access"}))
    sign_in(fake, UNREADABLE, *APPS)
    return fake


def draw(fake: FakeGitHub, folder: Path) -> str:
    """Make the page, and return its code."""
    file = folder / "apps.html"
    assert dashboard.main(["--page", str(file)], api=fake.url, now=NOW) == 0
    return file.read_text(encoding="utf-8")


def test_the_page_says_exactly_what_the_text_says(
    github: FakeGitHub, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Same words, same order, nothing more, and every app on it."""
    assert app_status.main(["show"], api=github.url) == 0
    text = json.loads(capsys.readouterr().out)
    lines = [app["line"] for app in (*text["apps"], *text["unreadable"])]

    words = PageReader(draw(github, tmp_path)).words

    assert len(lines) == len(APPS) + 1
    said = ["Your apps", text["summary"], *lines, *say_notes(NOW)]
    assert " ".join(words) == " ".join(said)
    assert not github.changes()


def test_the_text_holds_every_fact_on_the_page(
    github: FakeGitHub, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whoever gets no page misses nothing but the drawing."""
    title, *words = PageReader(draw(github, tmp_path)).words
    text = capsys.readouterr().out

    assert dashboard.main([], api=github.url, now=NOW) == 0
    assert capsys.readouterr().out == text
    assert title == "Your apps"
    assert " ".join(text.replace("\n- ", "\n").split()) == " ".join(words)


def test_the_text_reads_well_in_a_chat(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The sum comes first, then a bullet for each app, and how old it is."""
    put_app(fake, "o/live", APPS["o/live"])
    sign_in(fake, "o/live")

    assert dashboard.main([], api=fake.url, now=NOW) == 0
    path, read = say_notes(NOW)
    assert capsys.readouterr().out == (
        "1 app read.\n\n"
        "- o/live: Use. Nothing is open. The main branch passes its checks. "
        "Nothing waits on you.\n\n"
        f"{path}\n\n{read}\n"
    )


def test_what_needs_the_person_stands_out(github: FakeGitHub, tmp_path: Path) -> None:
    """A red main branch, an app out of reach and a question each look different."""
    looks = PageReader(draw(github, tmp_path)).looks

    assert looks["The main branch fails its checks."] == "broken"
    assert looks["The main branch passes its checks."] == ""
    assert looks["Waits on you: your stops on the scope slider."] == "yours"
    assert looks["Nothing waits on you."] == ""
    assert [look for words, look in looks.items() if "couldn't be read" in words] == [
        "broken"
    ]


def test_each_app_is_drawn_at_its_step(github: FakeGitHub, tmp_path: Path) -> None:
    """The path is filled up to where the app is. One out of reach has no path."""
    build = ["done"] * 7 + ["here"] + [""] * 3

    assert PageReader(draw(github, tmp_path)).paths == [
        build,
        build,
        ["done"] * 4 + ["here"] + [""] * 6,
        ["done"] * 10 + ["here"],
    ]


def test_a_rescue_comes_before_the_path(fake: FakeGitHub, tmp_path: Path) -> None:
    """A half-built app starts one step earlier than a new one."""
    put_app(fake, "o/found", App())
    code = {"path": "app.py", "type": "blob", "sha": "ab"}
    fake.on("GET", "/repos/o/found/git/trees/HEAD", Answer(body={"tree": [code]}))
    sign_in(fake, "o/found")

    page = PageReader(draw(fake, tmp_path))

    assert "Rescue." in page.words
    assert page.paths == [["here"] + [""] * (len(STEPS) - 1)]


def test_the_notes_name_the_steps_and_the_time() -> None:
    """Whoever opens an old page can see that it's old."""
    assert say_notes(datetime.fromisoformat("2026-01-02T03:04:00+02:00")) == (
        "The path: Idea, Interview, Decide, Spec, Scope, Repo, Epic, Build, Look, "
        "Launch, Use. An app that began elsewhere starts with Rescue.",
        "Read from GitHub on January 2, 2026 at 01:04 UTC.",
    )


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_every_color_can_be_told_from_what_is_behind_it(theme: str) -> None:
    """Words and shapes pass WCAG AA in both themes."""
    colors = read_colors(TEMPLATE.read_text(encoding="utf-8"))[theme]

    for kind, pairs in PAIRS.items():
        for front, back in pairs:
            found = contrast(colors[front], colors[back])
            assert found >= NEEDED[kind], f"{front} on {back}, {theme}: {found:.2f}"
    assert {name for pairs in PAIRS.values() for pair in pairs for name in pair} == {
        *colors
    }


def test_the_style_sheet_uses_no_color_of_its_own() -> None:
    """Every color has a name, so the contrast test sees them all."""
    style = TEMPLATE.read_text(encoding="utf-8").partition("</style>")[0]
    rules = re.sub(r"--[\w-]+: light-dark\(.*?\);", "", style)

    assert "#" not in rules
    assert "rgb" not in rules


def test_a_name_never_becomes_code() -> None:
    """What GitHub sends is shown as words, even when it looks like a blank."""
    odd = {"repo": "o/r", "line": "<b>o/r</b>: __NOTES__ & <script>"}

    page = write_page(EMPTY | {"unreadable": [odd]}, NOW)

    assert PageReader(page).words[2:4] == ["<b>o/r</b>:", "__NOTES__ & <script>"]


def test_the_goblin_goes_in_its_place_once_it_is_drawn(tmp_path: Path) -> None:
    """Without the picture the page is whole, and with it nothing is read out twice."""
    picture = tmp_path / "goblin.svg"
    without = write_page(EMPTY, NOW, picture)
    picture.write_text("<svg><title>A goblin</title></svg>\n", encoding="utf-8")

    page = write_page(EMPTY, NOW, picture)

    assert 'class="goblin"' not in without
    assert '<div class="goblin" aria-hidden="true"><svg>' in page
    assert PageReader(page).words == PageReader(without).words


def test_an_empty_list_still_gets_an_answer(
    fake: FakeGitHub, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Somebody with no app yet hears that, in the text and on the page."""
    sign_in(fake)

    page = PageReader(draw(fake, tmp_path))

    text = capsys.readouterr().out
    assert text.startswith("There's no app on the list yet.\n\nThe path: ")
    assert page.words[1] == "There's no app on the list yet."
    assert not page.paths


def test_it_stops_when_the_list_cannot_be_read(
    fake: FakeGitHub, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No page is better than one with apps missing."""
    file = tmp_path / "apps.html"
    fake.on("GET", "/user", Answer(body={"login": "o"}))

    assert dashboard.main(["--page", str(file)], api=fake.url, now=NOW) == 3
    assert "Can't reach o/app-goblin-apps" in capsys.readouterr().err
    sign_in(fake)
    put_list(fake, "{")

    assert dashboard.main(["--page", str(file)], api=fake.url, now=NOW) == 1
    assert "is damaged" in capsys.readouterr().err
    assert not file.exists()


def test_the_text_comes_even_when_the_page_does_not(
    fake: FakeGitHub, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder that isn't there costs the drawing and nothing else."""
    sign_in(fake)
    file = tmp_path / "gone" / "apps.html"

    assert dashboard.main(["--page", str(file)], api=fake.url, now=NOW) == 1
    said = capsys.readouterr()
    assert "The page wasn't written: " in said.err
    assert said.out.startswith("There's no app on the list yet.")


def test_it_needs_a_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Without one there's nothing to ask GitHub with."""
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    assert dashboard.main(["--page", str(tmp_path / "apps.html")]) == 1
    assert "Set GH_TOKEN first" in capsys.readouterr().err
