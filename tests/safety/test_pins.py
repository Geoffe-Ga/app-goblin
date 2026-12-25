"""An outside action can't change under the owner's feet."""

from pathlib import Path

import pytest
import safety
from goblin.safety.pins import NO_VERSION, NOT_EXACT, find_unpinned
from goblin.safety.workflow_reader import UnreadableError
from goblin.safety.workflows import check_workflows

ROOT = Path(__file__).parent.parent.parent
TEMPLATES = sorted(
    path
    for path in (ROOT / "plugin" / "templates").rglob("*")
    if path.name.removesuffix(".tmpl").endswith((".yml", ".yaml"))
)
OWN = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
COMMIT = "ab" * 20
GOOD = f"actions/checkout@{COMMIT} # v7.0.1"


def with_action(action: str) -> str:
    """Write a workflow whose one step uses this action."""
    return f"on: push\njobs:\n  build:\n    steps:\n      - uses: {action}\n"


def test_there_are_templates_to_check() -> None:
    """An empty list would pass every check below."""
    assert TEMPLATES
    assert OWN


@pytest.mark.parametrize("path", [*TEMPLATES, *OWN], ids=lambda path: path.name)
def test_every_workflow_the_goblin_writes_is_pinned(path: Path) -> None:
    """A tag in any template fails the build, and so does one in this repo."""
    assert not list(find_unpinned(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda path: path.name)
def test_no_template_gives_keys_to_strangers(path: Path, tmp_path: Path) -> None:
    """What the goblin adds to someone's repo passes the goblin's own check."""
    folder = tmp_path / ".github" / "workflows"
    folder.mkdir(parents=True)
    (folder / "ci.yml").write_text(path.read_text(encoding="utf-8"), encoding="utf-8")

    report = check_workflows(tmp_path)

    assert not report.problems, report.text
    assert not report.unread, report.text


@pytest.mark.parametrize(
    "action",
    [
        GOOD,
        f"actions/cache/save@{COMMIT} # v5",
        f"'actions/checkout@{COMMIT}' # 7.0.1",
        f"docker://alpine@sha256:{'ab' * 32} # 3.22",
        "./.github/actions/setup",
    ],
)
def test_pinned_and_own_actions_are_fine(action: str) -> None:
    """The owner's own actions change only when the owner changes them."""
    assert not list(find_unpinned(with_action(action)))


@pytest.mark.parametrize(
    "action, reason",
    [
        ("actions/checkout@v7", NOT_EXACT),
        ("actions/checkout@v7.0.1 # v7.0.1", NOT_EXACT),
        ("actions/checkout@main", NOT_EXACT),
        ("actions/checkout", NOT_EXACT),
        (f"actions/checkout@{COMMIT[:7]} # v7.0.1", NOT_EXACT),
        (f"actions/checkout@{COMMIT}0 # v7.0.1", NOT_EXACT),
        ("actions/checkout@${{ matrix.version }}", NOT_EXACT),
        ("docker://alpine:3.22", NOT_EXACT),
        ("''", NOT_EXACT),
        (f"actions/checkout@{COMMIT}", NO_VERSION),
        (f"actions/checkout@{COMMIT} # the newest", NO_VERSION),
    ],
)
def test_anything_that_can_change_is_named(action: str, reason: str) -> None:
    """With the line where it stands."""
    (found,) = find_unpinned(with_action(action))

    assert (found.line, found.reason) == (5, reason)


def test_a_workflow_called_from_elsewhere_counts() -> None:
    """A whole job can come from outside too."""
    text = (
        "on: push\njobs:\n  build:\n    uses: them/shared/.github/workflows/x.yml@v1\n"
    )

    assert [found.line for found in find_unpinned(text)] == [4]


def test_a_workflow_that_cannot_be_read_is_not_a_yes() -> None:
    """Nobody knows what it uses."""
    with pytest.raises(UnreadableError):
        list(find_unpinned("on: &a push"))


@pytest.mark.parametrize(
    "texts, code, out, err",
    [
        (
            [with_action(GOOD)],
            0,
            "Each outside action is pinned to a full commit.\n",
            "",
        ),
        (
            [with_action("a/b@v1"), with_action(GOOD)],
            1,
            f"0.yml, line 5: {NOT_EXACT}.\n",
            "",
        ),
        (["on: &a push"], 3, "", "0.yml couldn't be read, so it isn't checked.\n"),
        (
            [with_action("a/b@v1"), "on: &a push"],
            1,
            f"0.yml, line 5: {NOT_EXACT}.\n",
            "1.yml couldn't be read, so it isn't checked.\n",
        ),
    ],
    ids=["pinned", "a tag", "unread", "both"],
)
def test_the_command_names_the_file_and_the_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    texts: list[str],
    code: int,
    out: str,
    err: str,
) -> None:
    """A script can stop on the answer."""
    monkeypatch.chdir(tmp_path)
    names = [f"{number}.yml" for number in range(len(texts))]
    for name, text in zip(names, texts, strict=True):
        Path(name).write_text(text, encoding="utf-8")

    assert safety.main(["pins", *names]) == code

    streams = capsys.readouterr()
    assert (streams.out, streams.err) == (out, err)
