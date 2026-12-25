"""The picks become one more epic of the plan, and each issue names its part."""

from pathlib import Path
from typing import Any

import design
import file_epic
import pytest

from tests.epic.conftest import agree, change, file, issue, planning, write
from tests.epic.fake_repo import FakeRepo

SKILLS = Path(__file__).parents[2] / "plugin" / "skills"
PASTED = """\
# Salon design overhaul: my picks

Picked on December 24, 2026 in the Salon design choices page. Please build them.

1. Typeface: High contrast
   Headings Instrument Serif 400, in #2a1810.
2. Home layout: Today (unchanged)
   One list.
   My note: the times first, please.
1. Phone: no
2. Mail: yes
3. Icons: Today (unchanged) (not picked, keep today)
   No icons.
4. Second color: Plum
   #6b2d5c for links.

Also: 5. Motion: none, ever

Keep while building:
- Every text pairing passes WCAG 2.2 AA.

End of my picks.
"""
LATER = """\
# Salon design overhaul: my picks

1. Icons: Hand-drawn (not picked, use the suggested one)
   Wavy lines.

Keep while building:
- Nothing new.

End of my picks.
"""


def pick(app: Path, pasted: str, day: str = "2026-12-24") -> None:
    """Save the picks the way the design skill does."""
    block = app.parent / "pasted.txt"
    block.write_text(pasted, encoding="utf-8")
    command = ["save", "--folder", str(app), "--picks", str(block), "--date", day]
    assert design.main(command) == 0


def plan_look(app: Path, *builds: list[str]) -> None:
    """Add a new look to the plan, as an epic with an issue for each list."""

    def how(held: dict[str, Any]) -> None:
        issues = [
            issue(held, "E1.1")
            | {"id": f"E3.{number}", "title": f"feat(look): part {number}"}
            | {"builds": names, "makes": [], "files": ["page/index.html"]}
            | {"context": "The page works.", "examples": "The page in its new look."}
            for number, names in enumerate(builds, 1)
        ]
        epic = {"id": "E3", "title": "A new look", "outcome": "It looks new."}
        held["epics"].append(epic | {"issues": issues})

    change(app, how)


def test_each_issue_names_its_part_of_the_design(app: Path) -> None:
    """The words stay in one place, so an issue can't say an older color."""
    pick(app, PASTED)
    plan_look(app, ["design:typeface", "design:second-color"], ["design:home-layout"])

    assert write(app) == 0
    first = planning(app, "epic/E3.1.md").read_text(encoding="utf-8")
    assert (
        "\n\n### Its part of the design\n\n"
        "- **Typeface:** High contrast. It's pick 1 of December 24, 2026.\n"
        "- **Second color:** Plum. It's pick 4 of December 24, 2026.\n\n"
        "The words of each pick are in `docs/goblin/DESIGN.md`, under that day. Go by "
        'those. What it says there under "Also:" and "Keep while building:" holds for '
        "this issue too.\n\n## Output format\n\n"
    ) in first
    assert "#6b2d5c" not in first
    assert "### What the plan says" not in first
    second = planning(app, "epic/E3.2.md").read_text(encoding="utf-8")
    assert "- **Home layout:** Today (unchanged). It's pick 2 of " in second


def test_an_issue_can_build_a_feature_and_a_pick(app: Path) -> None:
    """A page that's new gets the new look right away."""
    pick(app, LATER)
    change(
        app,
        lambda held: issue(held, "E1.2").update(builds=["booking", "design:icons"]),
    )

    assert write(app) == 0
    page = planning(app, "epic/E1.2.md").read_text(encoding="utf-8")
    assert page.index("### What the plan says") < page.index("### Its part of the")


def test_nothing_gets_built_that_nobody_picked(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A list in a note is no pick, and neither is a part that stays as it is."""
    pick(app, PASTED)
    plan_look(app, ["design:icons", "design:phone", "design:motion"])

    assert write(app) == 1
    problems = capsys.readouterr().err
    for name in ("icons", "phone", "motion"):
        assert (
            f"- E3.1 builds design:{name}, and the picks in DESIGN.md don't ask for "
            "it. They ask for: design:typeface, design:home-layout, "
            "design:second-color.\n"
        ) in problems
    assert "the scope has no such feature" not in problems


def test_no_pick_is_left_out_of_a_new_look(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A note counts too, even on a part that stays."""
    pick(app, PASTED)
    assert write(app) == 0

    plan_look(app, ["design:typeface"])
    assert write(app) == 1
    assert capsys.readouterr().err.endswith(
        "- No issue builds the pick for Home layout (`design:home-layout`).\n"
        "- No issue builds the pick for Second color (`design:second-color`).\n"
    )


def test_says_when_a_pick_lost_its_words(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody could build it, and "nobody asked for it" would be wrong."""
    pick(app, PASTED)
    page = planning(app, "DESIGN.md")
    text = page.read_text(encoding="utf-8")
    page.write_text(
        text.replace("   #6b2d5c for links.\n", "5. Paper: Today (unchanged)\n"),
        encoding="utf-8",
    )
    assert write(app) == 0
    plan_look(app, ["design:typeface", "design:home-layout", "design:second-color"])

    assert write(app) == 1
    assert capsys.readouterr().err.endswith(
        "\n- The pick for Second color has no words under it in DESIGN.md. Put them "
        "back from the block that the person pasted.\n"
    )

    pick(app, PASTED, "2027-03-01")
    assert write(app) == 0


def lose_words(app: Path, words: str) -> None:
    """Take the line under a pick out of DESIGN.md."""
    page = planning(app, "DESIGN.md")
    text = page.read_text(encoding="utf-8")
    page.write_text(text.replace(f"   {words}\n", ""), encoding="utf-8")


def test_an_older_pick_doesnt_hide_a_lost_one(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Both rounds asked for a second color, and only the older one has its words."""
    pick(app, PASTED)
    plan_look(app, ["design:typeface", "design:home-layout", "design:second-color"])
    pick(app, PASTED.replace("#6b2d5c", "#224466"), "2027-03-01")
    lose_words(app, "#224466 for links.")

    assert write(app) == 1
    problems = capsys.readouterr().err
    assert "- The pick for Second color has no words under it" in problems
    assert "don't ask for" not in problems


def test_a_pick_lost_in_an_older_round_is_over(app: Path) -> None:
    """Only the newest round still needs its issues."""
    pick(app, PASTED)
    lose_words(app, "#6b2d5c for links.")
    pick(app, LATER, "2027-03-01")
    plan_look(app, ["design:typeface", "design:home-layout", "design:icons"])

    assert write(app) == 0


def test_a_numbered_list_in_the_last_note_is_no_pick(app: Path) -> None:
    """It has nothing under it either, but its numbers start again."""
    links = "   #6b2d5c for links.\n"
    noted = f"{links}   My note: two more things.\n1. Foo: bar\n2. Baz: qux\n"
    pick(app, PASTED.replace(links, noted))
    plan_look(app, ["design:typeface", "design:home-layout", "design:second-color"])

    assert write(app) == 0


def test_a_second_round_leaves_the_first_ones_issues_alone(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They're built already. Only the newest picks still need theirs."""
    pick(app, PASTED)
    names = ["design:typeface", "design:home-layout", "design:second-color"]
    plan_look(app, names)
    pick(app, LATER, "2027-03-01")

    assert write(app) == 1
    assert capsys.readouterr().err.endswith(
        "\n- No issue builds the pick for Icons (`design:icons`).\n"
    )
    names.append("design:icons")
    change(app, lambda held: issue(held, "E3.1").update(builds=names))
    assert write(app) == 0
    page = planning(app, "epic/E3.1.md").read_text(encoding="utf-8")
    assert "- **Icons:** Hand-drawn (not picked, use the suggested one). It's" in page
    assert "- **Typeface:** High contrast. It's pick 1 of December 24, 2026.\n" in page


def test_without_picks_no_issue_can_name_one(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The message shows that there's nothing to go by yet."""
    plan_look(app, ["design:typeface"])

    assert write(app) == 1
    assert "They ask for: nothing.\n" in capsys.readouterr().err


def test_a_design_outside_the_app_isnt_read(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A link could lead to somebody else's words."""
    other = app.parent / "other.md"
    other.write_text("Not yours.", encoding="utf-8")
    planning(app, "DESIGN.md").symlink_to(other)

    assert file_epic.main(["write", "--folder", str(app)]) == 1
    assert "is behind a link" in capsys.readouterr().err


def test_a_new_look_is_filed_once_after_what_was_built(
    app: Path, repo: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The issues come in order, and what's on GitHub already stays as it is."""
    file(app, repo)
    for each in repo.issues:
        each["state"] = "closed"
    pick(app, PASTED)
    plan_look(app, ["design:typeface", "design:second-color"], ["design:home-layout"])
    agree(app, repo)
    capsys.readouterr()

    assert file(app, repo) == 0
    before = (
        "Filed before, and left as it is: E1 (#1), E1.1 (#2), E1.2 (#3), E2 (#4), "
        "E2.1 (#5)"
    )
    assert capsys.readouterr().out == (
        f"Filed: E3 (#6), E3.1 (#7), E3.2 (#8).\n{before}.\n"
    )
    assert repo.children[6] == [7, 8]
    assert "- **Must be merged first:** #7\n" in repo.carrying("E3.2")["body"]
    assert "- **Home layout:** Today" in repo.carrying("E3.2")["body"]

    assert file(app, repo) == 0
    assert not repo.fake.changes()
    assert capsys.readouterr().out == (f"{before}, E3 (#6), E3.1 (#7), E3.2 (#8).\n")


def test_the_newest_pick_wins_until_an_issue_is_closed(
    app: Path, repo: FakeRepo
) -> None:
    """An older issue that's still open shows the newer one. The skill says so."""
    file(app, repo)
    pick(app, PASTED)
    plan_look(app, ["design:typeface"], ["design:home-layout", "design:second-color"])
    agree(app, repo)
    assert file(app, repo) == 0
    closed = repo.carrying("E3.1")
    closed["state"] = "closed"
    before = closed["body"]

    newer = PASTED.replace("Typeface: High contrast", "Typeface: Plain")
    pick(app, newer.replace("color: Plum", "color: Rust"), "2027-03-01")
    agree(app, repo)
    assert file(app, repo) == 0

    rust = "- **Second color:** Rust. It's pick 4 of March 1, 2027.\n"
    assert rust in planning(app, "epic/E3.2.md").read_text(encoding="utf-8")
    assert rust in repo.carrying("E3.2")["body"]
    assert repo.carrying("E3.1")["body"] == before
    skill = (SKILLS / "decide-design/SKILL.md").read_text(encoding="utf-8")
    assert (
        "An older issue that's still open then shows the newer pick, and one that's "
        "closed stays as it was."
    ) in skill
