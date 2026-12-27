"""The app opens to real people only after a full page and the person's yes."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import approvals
import deploy
import pytest
from goblin.approvals.source import Source, Yes
from goblin.deploy.budget import Budget, save
from goblin.deploy.prepare import Settings, prepare
from goblin.deploy.record import change_live
from goblin.deploy.site import Answer
from goblin.state.look import PLANNING_FILES, WAITING
from goblin.state.steps import Found, name_the_step

ADDRESS = "https://sample-salon.up.railway.app"
SAID = "2026-12-25T10:00"
IDEA = """\
# The idea

## Interview answers

- **A5. Sensitive data:** {words}
"""
KEEPS_PEOPLE = [
    *("--about-people", "names", "--about-people", "phone numbers"),
    *("--keeps", "opening hours", "--privacy-page", "/privacy"),
]
READY = ["--main-job", "book a visit.", "--who", "Anyone with the link."]


def backup_from(days_ago: int) -> dict[str, str]:
    """Return the proof of a backup that was tested some days ago."""
    made = datetime.now(UTC) - timedelta(days=days_ago)
    return {"at": f"{made:%Y-%m-%dT%H:%MZ}", "tables": "2", "rows": "31"}


@pytest.fixture(name="answers")
def live_answers(monkeypatch: pytest.MonkeyPatch) -> dict[tuple[str, str], Answer]:
    """Return what the live app says, for a test to change."""
    held = {
        ("GET", "/health"): Answer(200),
        ("GET", "/"): Answer(200, "Test version."),
        ("GET", "/privacy"): Answer(200, "What we keep"),
        ("POST", "/sign-up"): Answer(403),
    }
    monkeypatch.setattr(
        deploy, "open_site", {ADDRESS: lambda *asked: held[asked]}.__getitem__
    )
    return held


@pytest.fixture(name="salon")
def finished_app(app: Path, answers: dict[tuple[str, str], Answer]) -> Path:
    """Return an app that's live as a test version, with nothing missing."""
    assert answers
    prepare(app, Settings("Salon", "example/salon", "salon.server:app"))
    plan = app / "docs/goblin"
    plan.mkdir(parents=True)
    (plan / "IDEA.md").write_text(IDEA.format(words="None."), encoding="utf-8")
    change_live(app, address=ADDRESS, backup=backup_from(1))
    save(app, Budget(5), Yes("12", Source.CHAT))
    return app


@pytest.fixture(name="page")
def page_path(salon: Path) -> Path:
    """Return where the page for the yes goes."""
    return salon / "docs/goblin/LAUNCH_CHECK.md"


def ready(app: Path, *more: str) -> int:
    """Ask for the page."""
    return deploy.main(["ready", str(app), *READY, *more])


def test_the_page_says_what_a_yes_means(salon: Path, page: Path) -> None:
    """The person reads only this before they answer."""
    assert ready(salon, *KEEPS_PEOPLE) == 0

    said = page.read_text(encoding="utf-8")
    assert f"The app: {ADDRESS}\n" in said
    assert (
        "on your phone and do its main job yourself, from start to finish: book" in said
    )
    for line in (
        "- **Who can open it:** Anyone with the link.",
        "- **What it keeps about people:** names, phone numbers",
        "- **What else it keeps:** opening hours",
        "- **Privacy page:** /privacy tells people about it.",
        "- **The bill:** Railway emails them at $5.",
    ):
        assert f"{line}\n" in said
    assert "was restored and compared, and all 31 rows matched." in said


def test_an_app_that_keeps_nothing_needs_no_backup(salon: Path, page: Path) -> None:
    """There's nothing to lose, and nobody to tell."""
    change_live(salon, backup=None)

    assert ready(salon) == 0

    said = page.read_text(encoding="utf-8")
    assert "- **What it keeps:** nothing\n" in said
    assert "none, because the app keeps nothing about people." in said
    assert "Backup" not in said


def change(**facts: Any) -> Callable[[Path], None]:
    """Return a change to what's known about the live app."""
    return lambda app: change_live(app, **facts)


def write_idea(words: str) -> Callable[[Path], None]:
    """Return a change to what the interview found."""

    def write(app: Path) -> None:
        text = IDEA.format(words=words)
        (app / "docs/goblin/IDEA.md").write_text(text, encoding="utf-8")

    return write


def write_heading(heading: str) -> Callable[[Path], None]:
    """Return a change to how far the interview is."""

    def write(app: Path) -> None:
        text = IDEA.format(words="None.").replace("## Interview answers", heading)
        (app / "docs/goblin/IDEA.md").write_text(text, encoding="utf-8")

    return write


NOT_AGREED = [
    (write_heading(WAITING), "The answers in IDEA.md wait for a yes."),
    (write_heading("## Notes"), "The interview isn't done"),
]


@pytest.mark.parametrize(
    ("break_it", "missing"),
    [
        *NOT_AGREED,
        (change(backup=None), "There's no tested backup, and the app keeps things"),
        (change(backup={"at": "soon"}), "There's no tested backup"),
        (change(backup=backup_from(8)), "that's more than a week ago"),
        (change(budget=None), "There's no answer about the bill yet."),
        (change(address=None), "The app isn't live yet."),
        (
            write_idea("Health notes. Advice: not yet."),
            "Health notes. Advice: not yet.",
        ),
    ],
)
def test_names_what_is_missing_and_writes_nothing(
    salon: Path,
    page: Path,
    capsys: pytest.CaptureFixture[str],
    break_it: Callable[[Path], None],
    missing: str,
) -> None:
    """A page that isn't true must not get a yes."""
    break_it(salon)

    assert ready(salon, *KEEPS_PEOPLE) == 1

    said = capsys.readouterr().err
    assert said.startswith("Not ready to launch.\n- ")
    assert missing in said
    assert said.count("\n- ") == 1
    assert not page.exists()


def test_people_have_to_be_able_to_read_what_is_kept(
    salon: Path,
    answers: dict[tuple[str, str], Answer],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A path to a page that isn't there is no privacy page."""
    assert ready(salon, "--about-people", "names") == 1
    assert "needs a page that tells them what, why" in capsys.readouterr().err

    answers["GET", "/privacy"] = Answer(404)
    assert ready(salon, *KEEPS_PEOPLE) == 1
    assert "The privacy page /privacy answered 404." in capsys.readouterr().err


def test_a_privacy_page_somewhere_else_is_refused(salon: Path) -> None:
    """It has to be part of the app."""
    with pytest.raises(SystemExit):
        ready(salon, "--privacy-page", "https://example.com/privacy")


def launch(app: Path) -> int:
    """Open the app."""
    return deploy.main(["launch", str(app), "--message", SAID])


def say_yes(app: Path) -> None:
    """Show the page and store the person's yes to it."""
    folder = ["launch", "--folder", str(app)]
    assert approvals.main(["ask", *folder, "--file", "LAUNCH_CHECK.md"]) == 0
    stored = [*folder, "--message", SAID, "--from", "chat"]
    assert approvals.main(["record", *stored]) == 0


def test_the_mark_goes_only_after_the_yes(
    salon: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The step finder says "launched" from then on, and not before."""
    launched = salon / "salon/launched.txt"
    assert ready(salon, *KEEPS_PEOPLE) == 0

    assert launch(salon) == 1
    assert "No launch yes is recorded" in capsys.readouterr().err
    assert not launched.exists()
    assert not (salon / "docs/goblin/LAUNCH.md").exists()

    say_yes(salon)

    assert launch(salon) == 0
    assert "after the owner's yes" in launched.read_text(encoding="utf-8")
    assert ADDRESS in (salon / "docs/goblin/LAUNCH.md").read_text(encoding="utf-8")
    assert capsys.readouterr().out.splitlines()[-3:-1] == [
        "Wrote salon/launched.txt",
        "Wrote docs/goblin/LAUNCH.md",
    ]


@pytest.mark.parametrize(("break_it", "missing"), NOT_AGREED)
def test_nothing_opens_while_the_interview_waits(
    salon: Path,
    capsys: pytest.CaptureFixture[str],
    break_it: Callable[[Path], None],
    missing: str,
) -> None:
    """The answers can be opened again after the yes to the launch."""
    assert ready(salon, *KEEPS_PEOPLE) == 0
    say_yes(salon)
    break_it(salon)

    assert launch(salon) == 1

    assert missing in capsys.readouterr().err
    assert not (salon / "salon/launched.txt").exists()


def test_opens_an_app_with_a_folder_for_each_side(salon: Path) -> None:
    """The file that opens it goes beside the server's code."""
    (salon / "backend").mkdir()
    (salon / "salon").rename(salon / "backend/salon")
    ready(salon, *KEEPS_PEOPLE)
    say_yes(salon)

    assert launch(salon) == 0
    assert (salon / "backend/salon/launched.txt").exists()


def test_a_page_that_changed_after_the_yes_needs_another(
    salon: Path, page: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They said yes to another version."""
    ready(salon, *KEEPS_PEOPLE)
    say_yes(salon)
    page.write_text("- **What it keeps:** nothing\n", encoding="utf-8")

    assert launch(salon) == 1
    assert "changed after the launch yes" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("break_it", "missing"),
    [
        (change(backup=backup_from(8)), "that's more than a week ago"),
        (change(address=None), "The app isn't live yet."),
        (write_idea("Health notes. Advice: not yet."), "Advice: not yet."),
    ],
)
def test_looks_again_right_before_it_opens(
    salon: Path,
    capsys: pytest.CaptureFixture[str],
    break_it: Callable[[Path], None],
    missing: str,
) -> None:
    """Days can go by before a yes."""
    ready(salon, *KEEPS_PEOPLE)
    say_yes(salon)
    break_it(salon)

    assert launch(salon) == 1

    said = capsys.readouterr().err
    assert said.startswith("Not ready to launch.\n- ")
    assert missing in said
    assert not (salon / "salon/launched.txt").exists()


def test_the_privacy_page_has_to_stay(
    salon: Path,
    answers: dict[tuple[str, str], Answer],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The page that they said yes to names it."""
    ready(salon, *KEEPS_PEOPLE)
    say_yes(salon)
    answers["GET", "/privacy"] = Answer(404)

    assert launch(salon) == 1
    assert "- The privacy page /privacy answered 404." in capsys.readouterr().err


def test_an_app_that_keeps_nothing_opens_without_a_backup(salon: Path) -> None:
    """Looking again asks for no more than the first look did."""
    change_live(salon, backup=None)
    ready(salon)
    say_yes(salon)

    assert launch(salon) == 0


def test_an_app_with_no_mark_to_take_away_is_named(
    salon: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The file would land nowhere, and the app would stay as it is."""
    ready(salon, *KEEPS_PEOPLE)
    say_yes(salon)
    (salon / "salon/stage.py").unlink()

    assert launch(salon) == 1
    assert "should be one stage.py" in capsys.readouterr().err


def test_the_step_finder_knows_the_file_the_launch_leaves() -> None:
    """The page before the yes isn't one of the files that move the app on."""
    built = frozenset(PLANNING_FILES)
    found = Found(built, interview_done=True, has_repo=True, issues="closed")

    assert name_the_step(found).step == "Use"
    assert "LAUNCH_CHECK.md" not in PLANNING_FILES
