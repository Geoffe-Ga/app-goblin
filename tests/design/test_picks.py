"""The picks a person pastes reach DESIGN.md without one character changed."""

from collections.abc import Callable
from pathlib import Path

import design
import pytest
from goblin.design import picks

PASTED = """\
# Salon design overhaul: my picks

Picked on December 24, 2026 in the Salon design choices page. Please build them.

1. Typeface: High contrast
   Headings Instrument Serif 400; body Instrument Sans.
   My note: not too fancy  \t
1. really: not at all
2. Icons: No icons (unchanged) (not picked, keep today)
   No icons.

Also: 1. my café is über-pink
```
3. not: a pick
```

Keep while building:
- Every text pairing passes WCAG 2.2 AA.

End of my picks.
"""
KEPT = """\
# How it looks

## December 24, 2026

The picks, word for word:

````text
{pasted}````
"""
Save = Callable[..., int]


@pytest.fixture(name="kept")
def find_design_file(tmp_path: Path) -> Path:
    """Make an app's folder with a plan, and return where its picks belong."""
    (tmp_path / "app" / "docs" / "goblin").mkdir(parents=True)
    return tmp_path / "app" / "docs" / "goblin" / "DESIGN.md"


@pytest.fixture(name="save")
def save_picks(tmp_path: Path, kept: Path) -> Save:
    """Return a way to save a pasted block for the app."""

    def save(pasted: str | bytes, day: str = "2026-12-24") -> int:
        held = pasted.encode() if isinstance(pasted, str) else pasted
        (tmp_path / "pasted.txt").write_bytes(held)
        app = str(kept.parents[2])
        pasted_in = str(tmp_path / "pasted.txt")
        return design.main(
            ["save", "--folder", app, "--picks", pasted_in, "--date", day]
        )

    return save


def test_the_file_holds_exactly_what_was_pasted(
    save: Save, kept: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Accents, trailing spaces and fences in a note all stay."""
    assert save(PASTED) == 0

    assert kept.read_text(encoding="utf-8") == KEPT.format(pasted=PASTED)
    assert capsys.readouterr().out == f"Added to {kept}\n"


def test_windows_line_ends_stay_as_they_came(save: Save, kept: Path) -> None:
    """A copy from Windows is whole too."""
    pasted = PASTED.replace("\n", "\r\n").encode()

    assert save(pasted) == 0
    assert pasted in kept.read_bytes()


def test_a_missing_last_line_end_is_added_outside_the_words(
    save: Save, kept: Path
) -> None:
    """Without one, the fence would run into the last line."""
    assert save(PASTED.rstrip("\n")) == 0
    assert kept.read_text(encoding="utf-8") == KEPT.format(pasted=PASTED)


def test_later_picks_go_under_the_earlier_ones(save: Save, kept: Path) -> None:
    """Nothing in the file is replaced, and the title comes once."""
    changed = PASTED.replace("High contrast", "Rounded")
    save(PASTED)
    before = kept.read_bytes()

    assert save(changed, "2027-01-02") == 0

    held = kept.read_bytes()
    assert held.startswith(before + b"\n## January 2, 2027\n\n")
    assert held.count(b"# How it looks\n") == 1
    assert changed.encode() in held


def test_a_file_written_by_hand_is_added_to(save: Save, kept: Path) -> None:
    """It may not end its last line."""
    kept.write_bytes(b"# Our look\n\nPink.")

    assert save(PASTED) == 0
    assert kept.read_bytes().startswith(b"# Our look\n\nPink.\n\n## December 24")


def test_the_same_picks_twice_are_kept_once(
    save: Save, kept: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A step that runs again changes nothing."""
    save(PASTED)
    before = kept.read_bytes()
    capsys.readouterr()

    assert save(PASTED, "2026-12-25") == 0

    assert kept.read_bytes() == before
    assert capsys.readouterr().out == f"{kept} already ends with these picks.\n"


@pytest.mark.parametrize(
    ("pasted", "reason"),
    [
        ("", "The first line should be"),
        ("Here you go!\n" + PASTED, "The first line should be"),
        (PASTED.replace("1. ", ""), "Pick 1 is missing."),
        (PASTED.replace("2. Icons", "3. Icons"), "Pick 2 is missing."),
        (PASTED[: PASTED.index("Keep while")], "The end is missing"),
        (PASTED[: PASTED.index("- Every")], "The end is missing"),
        (PASTED[: PASTED.index(" WCAG")], "The end is missing"),
        (PASTED[: PASTED.index("End of")], "Ask them to copy it again."),
        (PASTED[: PASTED.index(" my picks.\n")], "The end is missing"),
        (PASTED[: PASTED.index("1. Type")], "There are no picks in it."),
    ],
)
def test_a_block_that_is_not_whole_is_refused(
    save: Save,
    kept: Path,
    capsys: pytest.CaptureFixture[str],
    pasted: str,
    reason: str,
) -> None:
    """Half the picks would build half a look, and nobody would know."""
    assert save(pasted) == 1

    assert reason in capsys.readouterr().err
    assert not kept.exists()


def test_a_folder_without_a_plan_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It's more likely the wrong folder than an app with no plan."""
    (tmp_path / "pasted.txt").write_text(PASTED, encoding="utf-8")
    pasted_in = str(tmp_path / "pasted.txt")

    given = ["save", "--folder", str(tmp_path), "--picks", pasted_in]
    assert design.main([*given, "--date", "2026-12-24"]) == 1

    assert "has no docs/goblin. Is it the app's folder?" in capsys.readouterr().err
    assert [path.name for path in tmp_path.iterdir()] == ["pasted.txt"]


def test_never_writes_through_a_link(
    tmp_path: Path, save: Save, kept: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A repo from outside could point the file anywhere."""
    kept.symlink_to(tmp_path / "elsewhere.md")

    assert save(PASTED) == 1

    assert f"{kept} is behind a link." in capsys.readouterr().err
    assert not (tmp_path / "elsewhere.md").exists()


def test_a_file_that_cannot_hold_the_picks_is_reported(
    save: Save, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A full disk can cut a file short without a word."""

    def cut_short(path: Path, part: bytes) -> None:
        path.write_bytes(part[:-20])

    monkeypatch.setattr(picks, "append", cut_short)

    assert save(PASTED) == 1
    assert "doesn't hold what was pasted" in capsys.readouterr().err
