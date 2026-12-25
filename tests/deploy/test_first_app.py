"""The page about a first live app holds nothing private and works on a phone."""

import re
from html.parser import HTMLParser
from pathlib import Path

import deploy
import pytest
from goblin.deploy.first_app import PageError, Story, make_page
from goblin.deploy.record import change_live
from goblin.design.checks import contrast

ADDRESS = "https://sample-salon.up.railway.app"
STORY = Story(
    "Nails & Co",
    ("Book a visit in under a minute.", "See <today's> openings."),
    ("No passwords, because my customers forget them.",),
)
# Put together here, so that no scanner takes this file for a leak.
MADE_UP_KEY = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc"
WORDS_ON = (
    ("--words", "--page"),
    ("--quiet", "--page"),
    ("--on-button", "--button"),
    ("--on-mark", "--mark"),
)


@pytest.fixture(name="launched")
def launched_app(tmp_path: Path) -> Path:
    """Return an app that launched."""
    plan = tmp_path / "docs/goblin"
    plan.mkdir(parents=True)
    change_live(tmp_path, address=ADDRESS)
    text = f"# Launched\n\n{ADDRESS} is open to real people since 2026-12-05. [What]\n"
    (plan / "LAUNCH.md").write_text(text, encoding="utf-8")
    (tmp_path / "salon").mkdir()
    (tmp_path / "salon/launched.txt").touch()
    return tmp_path


class Reader(HTMLParser):
    """Collects what a visitor sees and what the page loads."""

    def __init__(self, page: str) -> None:
        """Read the page."""
        super().__init__()
        self.said: list[str] = []
        self.leads_to: list[str] = []
        self.tags: set[str] = set()
        self.feed(page)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Note the tag and where it leads."""
        self.tags.add(tag)
        self.leads_to += [str(v) for name, v in attrs if name in {"href", "src"}]

    def handle_data(self, data: str) -> None:
        """Note the words."""
        self.said.append(data.strip())


def test_holds_the_link_what_was_built_and_what_they_decided(launched: Path) -> None:
    """Their words show as they wrote them, and never as code."""
    page = Reader(make_page(launched, STORY))

    assert page.leads_to == [ADDRESS]
    assert {*STORY.built, *STORY.decided} <= {*page.said}
    assert "Nails & Co is live" in page.said
    assert "Open since December 5, 2026." in page.said


def test_finds_the_launch_in_an_app_with_a_folder_for_each_side(launched: Path) -> None:
    """The server's code is one folder further down there."""
    (launched / "backend").mkdir()
    (launched / "salon").rename(launched / "backend/salon")

    assert ADDRESS in make_page(launched, STORY)


def test_loads_nothing_from_anywhere(launched: Path) -> None:
    """A page that phones home would tell on its visitors."""
    text = make_page(launched, STORY)

    assert not Reader(text).tags & {"script", "img", "link", "iframe"}
    assert not re.search(r"url\(|@import", text)
    assert not re.search(r"__[A-Z]+__", text)


def test_works_at_phone_width(launched: Path) -> None:
    """A long word breaks, and no part has a width of its own."""
    text = make_page(launched, STORY)

    assert 'content="width=device-width, initial-scale=1"' in text
    assert "overflow-wrap: anywhere;" in text
    assert not re.search(r"(?<!max-)width: \d", text)


def test_every_word_can_be_read_by_day_and_by_night(launched: Path) -> None:
    """Small words need a contrast of 4.5 to 1."""
    text = make_page(launched, STORY)
    day, night = (
        dict(re.findall(r"(--[\w-]+): (#[0-9a-f]{6});", block))
        for block in re.findall(r":root \{(.*?)\}", text, re.DOTALL)
    )

    for colors in (day, day | night):
        for front, back in WORDS_ON:
            assert contrast(colors[front], colors[back]) >= 4.5, (front, back)


@pytest.mark.parametrize(
    ("line", "kind"),
    [
        ("Write to ada@salon.test for help.", "an email address"),
        ("Call 555-010-4477.", "a phone number"),
        (f"The key is {MADE_UP_KEY}.", "a Stripe key"),
        ("The code is at https://github.com/example/salon.", "another link"),
        ("No pass\u200bwords.", "a character that can't be seen"),
        (" ", "should be one short sentence"),
        ("a" * 201, "should be one short sentence"),
    ],
)
def test_refuses_a_line_that_strangers_shouldnt_get(
    launched: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    line: str,
    kind: str,
) -> None:
    """The line isn't repeated, because the chat would hold it then."""
    out = tmp_path / "page.html"
    command = ["page", str(launched), "--name", "Salon", "--out", str(out)]

    code = deploy.main([*command, "--built", "Book.", "--decided", line])

    said = capsys.readouterr().err
    assert code == 1
    assert said.startswith("Line 1 of what was decided ")
    assert kind in said
    assert line.strip() == "" or line not in said
    assert not out.exists()


def test_a_line_is_named_by_its_own_place(launched: Path) -> None:
    """The same words can be there twice, and both have to go."""
    story = Story("Salon", ("Book.", "www.a.example"), ("www.a.example",))

    with pytest.raises(PageError) as refused:
        make_page(launched, story)

    assert str(refused.value).splitlines() == [
        "Line 2 of what was built has another link in it. Leave that out.",
        "Line 1 of what was decided has another link in it. Leave that out.",
    ]


def test_a_private_name_is_refused_too(
    launched: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The name is the biggest thing on the page."""
    command = ["page", str(launched), "--name", "a@b.co", "--out", str(tmp_path / "x")]

    assert deploy.main([*command, "--built", "Book.", "--decided", "Free."]) == 1
    assert "Line with the name has an email address" in capsys.readouterr().err


def test_writes_the_page(
    launched: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person sees it before anyone else."""
    out = tmp_path / "page.html"
    command = ["page", str(launched), "--name", "Salon", "--out", str(out)]

    assert deploy.main(command) == 1
    assert "what the person decided" in capsys.readouterr().err

    assert deploy.main([*command, "--built", "Book.", "--decided", "Free."]) == 0
    assert "<li>Book.</li>" in out.read_text(encoding="utf-8")
    assert "Show it to the person before anyone else" in capsys.readouterr().out


@pytest.mark.parametrize("gone", ["docs/goblin/LAUNCH.md", "salon/launched.txt"])
def test_a_test_version_has_no_page(launched: Path, gone: str) -> None:
    """It may not have launched yet, or the launch was taken back."""
    (launched / gone).unlink()

    with pytest.raises(PageError, match="hasn't launched yet, or it was taken back"):
        make_page(launched, STORY)


def test_an_app_with_no_address_has_nothing_to_link(launched: Path) -> None:
    """The record can be edited by hand."""
    change_live(launched, address=None)

    with pytest.raises(PageError, match="Nothing says where the app is"):
        make_page(launched, STORY)
