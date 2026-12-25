"""Planning files wait in a safe place, and reach the repo with nothing lost."""

import subprocess  # nosec B404 - runs git on files made here
from pathlib import Path

import planning_files
import pytest
from goblin.state.planning_files import git_hash

from tests.github.fake import Answer, FakeGitHub

TREE = "/repos/o/r/git/trees/HEAD?recursive=1"
# Bytes that a careless copy would change: line endings, no text and no end.
FILES = {
    "docs/goblin/IDEA.md": b"line\r\nline\n",
    "docs/goblin/SPEC.md": b"\xff\x00 no last line",
    "docs/goblin/sheets/decide.json": b"{}",
}


def write(folder: Path, files: dict[str, bytes]) -> Path:
    """Write files under a folder."""
    folder.mkdir(exist_ok=True)
    for name, held in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(held)
    return folder


def held_in(folder: Path) -> dict[str, bytes]:
    """Return every file under a folder with its bytes."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def put_on_github(fake: FakeGitHub, files: dict[str, bytes]) -> None:
    """Pretend that a repo's default branch holds these files."""
    tree = [
        {"path": name, "type": "blob", "sha": git_hash(held)}
        for name, held in files.items()
    ]
    fake.on("GET", TREE, Answer(body={"tree": tree}))


@pytest.fixture(name="waiting")
def make_waiting(tmp_path: Path) -> Path:
    """Make an app's folder with files waiting in it."""
    return write(tmp_path / "waiting", FILES)


@pytest.fixture(name="clone")
def make_clone(tmp_path: Path) -> Path:
    """Make a folder that looks like a clone of a new repo."""
    clone = write(tmp_path / "clone", {"README.md": b"# App"})
    (clone / ".git").mkdir()
    return clone


def copy(waiting: Path, clone: Path) -> int:
    """Copy the waiting files into the clone."""
    return planning_files.main(["copy", "--from", str(waiting), "--to", str(clone)])


def clear(waiting: Path, fake: FakeGitHub) -> int:
    """Remove the waiting copies that GitHub has."""
    return planning_files.main(
        ["clear", "--from", str(waiting), "--repo", "o/r"], api=fake.url
    )


def test_files_wait_in_the_channels_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Asking twice gives the same folder and leaves its files alone."""
    folder = tmp_path / "salon-booking"

    assert planning_files.main(["place", "salon-booking"], channel=tmp_path) == 0
    write(folder, FILES)
    assert planning_files.main(["place", "salon-booking"], channel=tmp_path) == 0

    assert capsys.readouterr().out == f"{folder}\n" * 2
    assert held_in(folder) == FILES


def test_with_no_folder_that_lasts_they_wait_in_the_chat(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder made here would be gone tomorrow."""
    channel = tmp_path / "missing"

    assert planning_files.main(["place", "salon"], channel=channel) == 0

    assert "Keep the files in the chat" in capsys.readouterr().out
    assert not channel.exists()


@pytest.mark.parametrize(
    "name", ["..", "a/b", "/etc", "", "Salon", "a b", "-a", "a--b", "a" * 61]
)
def test_an_app_name_cannot_lead_elsewhere(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """The name becomes a folder, so only a plain one will do."""
    assert planning_files.main(["place", "--", name], channel=tmp_path) == 1
    assert "small letters" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_copies_match_byte_for_byte_and_the_old_ones_stay(
    waiting: Path, clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A second run finds everything in place and changes nothing."""
    assert copy(waiting, clone) == 0
    assert copy(waiting, clone) == 0

    assert held_in(clone) == FILES | {"README.md": b"# App"}
    assert held_in(waiting) == FILES
    assert "docs/goblin/sheets/decide.json" in capsys.readouterr().out


def test_loose_files_arrive_in_docs_goblin(tmp_path: Path, clone: Path) -> None:
    """Only planning files move, whatever else is in the folder."""
    loose = write(tmp_path / "loose", {"IDEA.md": b"idea", "photo.png": b"x"})

    assert copy(loose, clone) == 0
    assert held_in(clone / "docs") == {"goblin/IDEA.md": b"idea"}


def test_never_replaces_a_different_file(
    waiting: Path, clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One clash stops the whole copy before anything is written."""
    theirs = {"docs/goblin/SPEC.md": b"theirs"}
    write(clone, theirs)

    assert copy(waiting, clone) == 1

    assert "different docs/goblin/SPEC.md" in capsys.readouterr().err
    assert held_in(clone / "docs") == {"goblin/SPEC.md": b"theirs"}


def test_never_writes_through_a_link(waiting: Path, clone: Path) -> None:
    """A broken link in the clone would send a file somewhere else."""
    elsewhere = clone.parent / "elsewhere"
    (clone / "docs" / "goblin").mkdir(parents=True)
    (clone / "docs" / "goblin" / "IDEA.md").symlink_to(elsewhere)

    assert copy(waiting, clone) == 1
    assert not elsewhere.exists()


@pytest.mark.parametrize("name", ["key.txt", "folder"])
def test_never_copies_what_a_link_points_to(
    waiting: Path, clone: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """A link could bring a private file into a public repo."""
    target = clone.parent / name
    if name == "folder":
        target.mkdir()
    else:
        target.write_text("private", encoding="utf-8")
    (waiting / "docs" / "goblin" / name).symlink_to(target)

    assert copy(waiting, clone) == 1
    assert "is a link" in capsys.readouterr().err
    assert not (clone / "docs").exists()


def test_copies_only_into_a_clone(
    waiting: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong path is a mistake to report."""
    assert copy(waiting, tmp_path) == 1
    assert "isn't a clone" in capsys.readouterr().err


def test_nothing_waiting_is_reported(
    tmp_path: Path, clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Moving nothing never looks like a success."""
    assert copy(tmp_path, clone) == 1
    assert "No planning files are waiting" in capsys.readouterr().err


def test_clears_the_copies_that_github_has(
    waiting: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Proven files go, and a second look finds nothing waiting."""
    put_on_github(fake, FILES)

    assert clear(waiting, fake) == 0

    assert "docs/goblin/IDEA.md" in capsys.readouterr().out
    assert not held_in(waiting)
    assert clear(waiting, fake) == 1


@pytest.mark.parametrize(
    "changed", [{}, {"docs/goblin/IDEA.md": b"line\nline\n"}], ids=["missing", "other"]
)
def test_one_unproven_file_keeps_them_all(
    waiting: Path,
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    changed: dict[str, bytes],
) -> None:
    """A changed line ending is a difference too."""
    others = {name: held for name, held in FILES.items() if "IDEA" not in name}
    put_on_github(fake, others | changed)

    assert clear(waiting, fake) == 1

    assert "the same docs/goblin/IDEA.md." in capsys.readouterr().err
    assert held_in(waiting) == FILES


def test_clears_nothing_when_github_does_not_answer(
    waiting: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """No answer proves nothing."""
    assert clear(waiting, fake) == 1
    assert "GitHub answered 404" in capsys.readouterr().err
    assert held_in(waiting) == FILES


def test_never_clears_a_clone(
    clone: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The files in a repo aren't waiting copies, even when GitHub has them."""
    write(clone, FILES)
    put_on_github(fake, FILES)

    assert clear(clone, fake) == 1
    assert "is a repo" in capsys.readouterr().err
    assert held_in(clone / "docs")


def test_clearing_needs_a_key(
    waiting: Path,
    fake: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Without a key there's no way to prove anything."""
    monkeypatch.delenv("GH_TOKEN")

    assert clear(waiting, fake) == 1
    assert capsys.readouterr().err == "No GitHub key. Set GH_TOKEN first.\n"


def test_the_hash_is_the_one_git_uses(tmp_path: Path) -> None:
    """The proof rests on it, so git itself is asked."""
    content = FILES["docs/goblin/IDEA.md"]
    result = subprocess.run(  # nosec B603 B607 - fixed command
        ["git", "hash-object", "--stdin"],
        input=content,
        capture_output=True,
        check=True,
        cwd=tmp_path,
    )

    assert git_hash(content) == result.stdout.decode().strip()
