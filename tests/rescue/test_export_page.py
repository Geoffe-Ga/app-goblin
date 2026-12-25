"""The page on getting the code out needs no terminal, and matches the scripts."""

import re
import shlex
import subprocess  # nosec B404 - runs the command on the page
import sys
import zipfile
from pathlib import Path

import pytest
import safety
from goblin.rescue.files import App
from goblin.rescue.page import write_page
from goblin.rescue.parts import draw_map

RESCUE = Path(__file__).parents[2] / "plugin" / "skills" / "rescue-audit"
PAGE = RESCUE / "references" / "export.md"
HEADINGS = re.compile(r"^## .+$", re.MULTILINE)


@pytest.fixture(name="text")
def read_page() -> str:
    """Return the whole page."""
    return PAGE.read_text(encoding="utf-8")


def command(text: str, start: str) -> list[str]:
    """Return the words of the one command that starts this way."""
    (line,) = re.findall(rf"^python3 {re.escape(start)} (.+)$", text, re.MULTILINE)
    return shlex.split(line)


def test_the_skill_sends_people_here() -> None:
    """A page that nothing points to is never read."""
    skill = (RESCUE / "SKILL.md").read_text(encoding="utf-8")

    assert "](references/export.md)" in skill


def test_every_builder_has_an_answer_for_each_way_out(text: str) -> None:
    """An empty box would leave someone stuck in the middle."""
    rows = re.findall(r"^\| (.+) \|$", text, re.MULTILINE)
    builders = [row.split(" | ") for row in rows[1:]]

    assert [row[0] for row in builders] == [
        *("Lovable", "Bolt", "Replit", "v0", "Base44", "Bubble")
    ]
    assert all(len(row) == 4 and all(row) for row in builders)


def test_a_map_by_hand_has_the_parts_that_the_script_writes(text: str) -> None:
    """The next steps read one kind of map, whoever made it."""
    (by_hand,) = re.findall(r"```markdown\n(.*?)```", text, re.DOTALL)
    written = write_page(draw_map(App()))

    assert HEADINGS.findall(by_hand) == HEADINGS.findall(written)
    assert by_hand.splitlines()[0] == written.splitlines()[0]


def test_the_key_check_takes_the_command_on_the_page(text: str) -> None:
    """Keys would reach the new repo if this one failed."""
    words = command(text, '"${CLAUDE_PLUGIN_ROOT}/scripts/safety.py"')

    assert safety.build_parser().parse_args(words).run is safety.run_secrets


def test_a_zip_file_cant_write_outside_its_folder(text: str, tmp_path: Path) -> None:
    """It comes from someone else, and its names could lead anywhere."""
    option, archive, folder = command(text, "-m zipfile")
    with zipfile.ZipFile(tmp_path / archive, "w") as packed:
        packed.writestr("../outside.txt", "x")
        packed.writestr("inside.txt", "x")

    subprocess.run(  # nosec B603 - the page's own command, on a file made here
        [sys.executable, "-m", "zipfile", option, archive, folder],
        cwd=tmp_path,
        check=True,
    )

    assert not list(tmp_path.glob("*.txt"))
    assert sorted(path.name for path in (tmp_path / folder).iterdir()) == [
        "inside.txt",
        "outside.txt",
    ]


def test_a_private_repo_in_the_persons_own_name(text: str) -> None:
    """Both ways to GitHub end there."""
    parts = dict(
        re.findall(r"^## (.+?)\n(.+?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    )

    assert "**their own account**" in parts["Send it to GitHub"]
    assert "**Private**" in parts["Send it to GitHub"]
    assert "**Private**" in parts["Bring it as a ZIP file"]
