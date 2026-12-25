"""A reskin takes its colors from the kit, so one change there reaches it all."""

import os
import re
import subprocess  # nosec B404 - runs git with fixed arguments
from pathlib import Path

import design
import pytest
from goblin.design.kit import make_kit, write_kit, write_tokens
from goblin.design.raw import Raw, explain, read_issue

KIT = make_kit("#0a2540", "#ffd400")
CLEAN = ".card { color: var(--color-ink); }\n"


class App:
    """An app in a git repo, with a kit, and a branch for its reskin."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.git("init", "--quiet", "--initial-branch=main")
        self.write("docs/goblin/kit.json", write_kit(KIT))
        self.write("static/tokens.css", write_tokens(KIT))
        self.write("static/app.css", ".old { color: #123456; }\n")
        self.commit()
        self.git("switch", "--quiet", "--create=reskin")

    def git(self, *arguments: str) -> None:
        """Run git with no settings from this computer."""
        fixed = {
            "PATH": os.environ["PATH"],
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        for who in ("AUTHOR", "COMMITTER"):
            fixed |= {
                f"GIT_{who}_NAME": "Goblin",
                f"GIT_{who}_EMAIL": "goblin@example.com",
            }
        subprocess.run(  # nosec B603 B607 - fixed command, test-only input
            ["git", *arguments], cwd=self.folder, env=fixed, check=True
        )

    def write(self, name: str, text: str) -> None:
        """Write a file, with its folder."""
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self) -> None:
        """Keep everything."""
        self.git("add", "--all")
        self.git("commit", "--quiet", "--message=Change")

    def check(self, *more: str) -> int:
        """Run the command on what the branch adds to main."""
        base = more or ("--base", "main")
        return design.main(["raw", "--folder", str(self.folder), *base])


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> App:
    """Return an app that's ready for its reskin."""
    return App(tmp_path)


def test_a_raw_color_in_a_reskin_fails_the_check(
    app: App, capsys: pytest.CaptureFixture[str]
) -> None:
    """The message has the file, the line and the token to use."""
    app.write("static/app.css", ".old { color: #123456; }\n.new { fill: #FFD400; }\n")
    app.commit()

    assert app.check() == 1
    said = capsys.readouterr().err
    assert "static/app.css:2 writes out #FFD400. Use var(--color-accent).\n" in said
    assert "#123456" not in said


def test_a_reskin_with_only_tokens_passes(
    app: App, capsys: pytest.CaptureFixture[str]
) -> None:
    """What was there before isn't this branch's to fix."""
    app.write("static/app.css", CLEAN)
    app.commit()

    assert app.check() == 0
    assert capsys.readouterr().out == "Every color in it comes from the kit.\n"


def test_a_color_that_the_branch_took_out_again_is_no_problem(app: App) -> None:
    """Only what would be merged counts."""
    app.write("static/app.css", ".new { color: #c8102e; }\n")
    app.commit()
    app.write("static/app.css", CLEAN)
    app.commit()

    assert app.check() == 0


@pytest.mark.parametrize(
    "name",
    ["docs/goblin/DESIGN.html", "static/logo.svg", "README.md", "static/new.css"],
)
def test_colors_that_belong_there_can_stay(app: App, name: str) -> None:
    """The picks, a picture, the words and the tokens themselves."""
    app.write(name, write_tokens(KIT))
    app.commit()

    assert app.check() == 0


def test_a_manifest_can_hold_the_color_that_no_token_can_reach(app: App) -> None:
    """The phone reads it before any style sheet."""
    app.write("static/app.webmanifest", '{\n"theme_color": "#0a2540"\n}\n')
    app.write("page.html", '<meta name="theme-color" content="#0a2540">\n')
    app.commit()

    assert app.check() == 0


def test_a_file_that_is_gone_is_no_problem(app: App) -> None:
    """There's nothing left in it."""
    (app.folder / "static/app.css").unlink()
    app.commit()

    assert app.check() == 0


def test_a_branch_with_nothing_new_does_not_pass(
    app: App, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty check would look like a good one."""
    assert app.check() == 1
    assert "nothing was checked" in capsys.readouterr().err


@pytest.mark.parametrize("base", ["nowhere", "--output=stolen"])
def test_a_base_that_is_not_there_does_not_pass(app: App, base: str) -> None:
    """And it can't be read as a setting for git."""
    assert app.check(f"--base={base}") == 1
    assert not [*app.folder.glob("stolen*")]


def test_an_issue_names_tokens_too(
    app: App, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whoever builds it takes the words of the issue as they are."""
    issue = app.folder / "issue.md"
    issue.write_text("Closes #238.\n\nButtons: #0a2540 with a 12px corner.\n", "utf-8")

    assert app.check("--issue", str(issue)) == 1
    assert "line 3 writes out #0a2540. Use var(--color-" in capsys.readouterr().err

    issue.write_text("Buttons: `var(--color-act)`, like #238 and #abc.\n", "utf-8")
    assert app.check("--issue", str(issue)) == 0


@pytest.mark.parametrize(
    ("text", "colors"),
    [
        ("a { color: red }", ["red"]),
        ("a { border: 1px solid White; }", ["White"]),
        ("a { background: linear-gradient(#abc, teal) }", ["#abc", "teal"]),
        ("a { --sun: #fd0 }", ["#fd0"]),
        ('<path fill="tomato" d="M0 0"/>', ["tomato"]),
        ("style={{ backgroundColor: 'navy' }}", ["navy"]),
        ('class="bg-[#0a2540]"', ["#0a2540"]),
        ("a { color: rgb(200 16 46 / 50%) }", ["rgb(200 16 46 / 50%)"]),
        (
            "a { color: oklch(0.7 0.1 200); fill: #c8102e }",
            ["oklch(0.7 0.1 200)", "#c8102e"],
        ),
        ("a { color: #c8102e; fill: #c8102e }", ["#c8102e"]),
        ("a { color: var(--color-red); fill: currentColor }", []),
        ("a { background: url(#c8102e) }", []),
        ('<a href="#facade">Our white house</a>', []),
        ("a { white-space: nowrap; color: inherit }", []),
        ("a { color: rgb(from var(--color-ink) r g b) }", []),
        ("&#123456; and page/#123456", []),
    ],
)
def test_what_counts_as_a_color(
    app: App, capsys: pytest.CaptureFixture[str], text: str, colors: list[str]
) -> None:
    """A word is only a color where a color goes."""
    app.write("page.html", text + "\n")
    app.commit()

    assert app.check() == bool(colors)
    said = capsys.readouterr().err
    assert re.findall(r"^page.html:1 writes out (.+?)\. ", said, re.MULTILINE) == colors


def test_a_palette_with_the_name_of_a_color_is_only_a_name() -> None:
    """An issue is prose. The values in it still count."""
    issue = "2. Color: Tomato\n   color: #fd0; ink #0a2540"

    assert [*read_issue(issue)] == [Raw("line 2", "#0a2540"), Raw("line 2", "#fd0")]


def test_without_a_kit_it_says_how_to_start_one(
    app: App, capsys: pytest.CaptureFixture[str]
) -> None:
    """There are no tokens to use yet."""
    (app.folder / "docs/goblin/kit.json").unlink()

    assert app.check() == 1
    assert "kit.json isn't there. Start a kit first" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("color", "advice"),
    [
        ("rgb(10, 37, 64)", "Use var(--color-act)."),
        (
            "#fed501",
            "The kit doesn't hold it. The nearest is var(--color-accent), #ffd400.",
        ),
        (
            "rgba(0, 0, 0, 0.2)",
            "color-mix(in srgb, var(--color-ink) 20%, transparent).",
        ),
        ("oklch(0.7 0.1 200)", "Use one of the kit's tokens."),
        ("white", "Use var(--color-surface)."),
        ("teal", "Use one of the kit's tokens."),
    ],
)
def test_the_advice_fits_the_color(color: str, advice: str) -> None:
    """The nearest token is a start. The person's kit decides."""
    said = explain(Raw("app.css:1", color), KIT)

    assert said.startswith(f"app.css:1 writes out {color}. ")
    assert advice in said
