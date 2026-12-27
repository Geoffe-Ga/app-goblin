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


def rename(folder: Path, name: str, channel: Path) -> int:
    """Give the app's folder another name."""
    given = ["rename", "--from", str(folder), "--to", name]
    return planning_files.main(given, channel=channel)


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


def test_a_folder_gets_its_apps_real_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The first name was a guess. Nothing in the folder is lost or changed."""
    planning_files.main(["place", "salon-booking"], channel=tmp_path)
    old = write(tmp_path / "salon-booking", FILES | {"notes.txt": b"mine"})
    capsys.readouterr()

    assert rename(old, "sunny-side", tmp_path) == 0

    assert capsys.readouterr().out == f"{tmp_path / 'sunny-side'}\n"
    assert held_in(tmp_path / "sunny-side") == FILES | {"notes.txt": b"mine"}
    assert not old.exists()


@pytest.mark.parametrize(
    "name, problem",
    [
        ("dog-walks", "dog-walks is there already. Pick another name."),
        ("../out", "Name the app in small letters"),
    ],
)
def test_a_new_name_never_replaces_or_leads_elsewhere(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, problem: str
) -> None:
    """Another app may have that name."""
    old = write(tmp_path / "salon", FILES)
    other = write(tmp_path / "dog-walks", {"docs/goblin/IDEA.md": b"walks"})

    assert rename(old, name, tmp_path) == 1

    assert problem in capsys.readouterr().err
    assert held_in(old) == FILES
    assert held_in(other) == {"docs/goblin/IDEA.md": b"walks"}


def test_only_a_folder_where_files_wait_is_renamed(
    tmp_path: Path, clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A slip in the path would move somebody else's work."""
    write(clone, FILES)
    uploads = write(tmp_path / "uploads", {"photo.png": b"x"})
    deep = write(tmp_path / "shelf", {}) / "salon"
    write(deep, FILES)

    for folder, problem in (
        (clone, "is a repo. Rename it on GitHub."),
        (uploads, 'isn\'t a folder that "place" made.'),
        (deep, 'isn\'t a folder that "place" made.'),
        (tmp_path / "gone", 'isn\'t a folder that "place" made.'),
    ):
        assert rename(folder, "sunny-side", tmp_path) == 1
        assert problem in capsys.readouterr().err
    assert not (tmp_path / "sunny-side").exists()
    assert held_in(deep) == FILES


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


@pytest.mark.parametrize("link", ["docs", "docs/goblin", "docs/goblin/IDEA.md"])
def test_never_writes_through_a_link(
    waiting: Path, clone: Path, capsys: pytest.CaptureFixture[str], link: str
) -> None:
    """A link in the clone would send the files somewhere else."""
    elsewhere = clone.parent / "elsewhere"
    if not link.endswith(".md"):
        elsewhere.mkdir()
    (clone / link).parent.mkdir(parents=True, exist_ok=True)
    (clone / link).symlink_to(elsewhere)

    assert copy(waiting, clone) == 1

    assert "leads docs/goblin/IDEA.md elsewhere" in capsys.readouterr().err
    assert not elsewhere.exists() or not list(elsewhere.iterdir())


@pytest.mark.parametrize(
    "link", ["docs", "docs/goblin", "docs/goblin/more", "docs/goblin/IDEA.md"]
)
def test_never_copies_what_a_link_points_to(
    tmp_path: Path, clone: Path, capsys: pytest.CaptureFixture[str], link: str
) -> None:
    """A link could bring a private file into a public repo."""
    private = write(tmp_path / "private", {"goblin/key.md": b"x", "key.md": b"x"})
    folder = tmp_path / "linked"
    (folder / link).parent.mkdir(parents=True)
    is_file = link.endswith(".md")
    (folder / link).symlink_to(private / "key.md" if is_file else private)

    assert copy(folder, clone) == 1

    assert "is a link" in capsys.readouterr().err
    assert not (clone / "docs").exists()


def test_a_broken_loose_link_is_not_overlooked(tmp_path: Path, clone: Path) -> None:
    """The person thinks there's an idea here, so silence would lose it."""
    loose = write(tmp_path / "loose", {"SPEC.md": b"spec"})
    (loose / "IDEA.md").symlink_to(tmp_path / "gone")

    assert copy(loose, clone) == 1
    assert not (clone / "docs").exists()


def test_a_copy_that_arrives_broken_is_reported(
    waiting: Path,
    clone: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A full disk can cut a file short."""

    def cut_short(path: Path, held: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(held[:1])

    monkeypatch.setattr("goblin.state.planning_files.write_new", cut_short)

    assert copy(waiting, clone) == 1

    assert "didn't arrive whole" in capsys.readouterr().err
    assert held_in(waiting) == FILES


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
