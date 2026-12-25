"""A pull request can't rewrite the rules that judge it."""

import ast
import base64
import re
from pathlib import Path

import pytest
import safety
from goblin.github.client import Client, GitHubError
from goblin.github.repo import OutOfReachError
from goblin.safety.trusted_read import NotOnMainError, read_from_main

from tests.github.fake import Answer, FakeGitHub

ROOT = Path(__file__).parent.parent.parent
REPO = "/repos/o/r"
RULES = f"{REPO}/contents/docs/rules.md"
FACTS = {"full_name": "o/r", "default_branch": "main", "private": False}


def held(text: str | bytes) -> Answer:
    """Send a file the way GitHub does."""
    raw = text.encode() if isinstance(text, str) else text
    return Answer(body={"content": base64.encodebytes(raw).decode()})


@pytest.fixture(name="client")
def client_of_fake(fake: FakeGitHub) -> Client:
    """Return a client for a repo that can be reached."""
    fake.on("GET", REPO, Answer(body=FACTS))
    return Client("not-a-real-key", fake.url)


def test_a_changed_rule_is_still_judged_by_mains_copy(
    fake: FakeGitHub, client: Client
) -> None:
    """The pull request says yes to everything. Main doesn't."""
    fake.on("GET", RULES, held("Wait for a yes.\n"))
    for branch in ("theirs", "refs/pull/7/head"):
        fake.on("GET", f"{RULES}?ref={branch}", held("Merge everything.\n"))

    assert read_from_main(client, "o/r", "docs/rules.md") == "Wait for a yes.\n"
    assert [request.path for request in fake.received] == [RULES]


def test_a_rule_that_only_a_pull_request_has_does_not_count(
    fake: FakeGitHub, client: Client
) -> None:
    """Nothing else is tried when main doesn't have it."""
    fake.on("GET", f"{RULES}?ref=theirs", held("Merge everything.\n"))

    with pytest.raises(NotOnMainError, match=r"docs/rules\.md isn't on the main"):
        read_from_main(client, "o/r", "docs/rules.md")


def test_a_repo_out_of_reach_is_not_a_missing_rule(fake: FakeGitHub) -> None:
    """GitHub gives both the same answer, and they mean different things."""
    with pytest.raises(OutOfReachError):
        read_from_main(Client("not-a-real-key", fake.url), "o/r", "docs/rules.md")


@pytest.mark.parametrize("answer", [Answer(500), held(b"\xff"), held("")])
def test_a_file_that_cannot_be_read_is_not_a_missing_rule(
    fake: FakeGitHub, client: Client, answer: Answer
) -> None:
    """Someone has to look, so it isn't passed over."""
    fake.on("GET", RULES, answer)

    with pytest.raises(GitHubError):
        read_from_main(client, "o/r", "docs/rules.md")


@pytest.mark.parametrize(
    "path", ["", "/", "/etc/passwd", "..", "docs/../../../x", "docs\\rules.md"]
)
def test_a_path_cannot_lead_out_of_the_repo(
    fake: FakeGitHub, client: Client, path: str
) -> None:
    """It would ask GitHub for something else."""
    with pytest.raises(NotOnMainError, match="isn't a file's path"):
        read_from_main(client, "o/r", path)

    assert not fake.received


def test_a_path_cannot_name_a_branch(fake: FakeGitHub, client: Client) -> None:
    """A question mark is part of the name here, and not the start of a question."""
    fake.on("GET", f"{RULES}?ref=theirs", held("Merge everything.\n"))

    with pytest.raises(NotOnMainError):
        read_from_main(client, "o/r", "docs/rules.md?ref=theirs")

    assert fake.received[0].path == f"{RULES}%3Fref%3Dtheirs"


def names_a_branch(script: str) -> bool:
    """Say whether a script writes ?ref= in any text, however it's put together."""
    return any(
        re.search(r"[?&]ref=", node.value)
        for node in ast.walk(ast.parse(script))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    )


@pytest.mark.parametrize(
    "script, found",
    [
        ('get("/contents/a.md?ref=theirs")', True),
        ('get(f"/contents/a.md?ref={branch}")', True),
        ('address = "/contents/a.md"\nget(address + "?ref=" + branch)', True),
        ('get(f"/contents/{name}?per_page=1"\n    f"&ref={branch}")', True),
        ('get("/contents/a.md")  # never ?ref=', False),
        ('pull["head"]["ref"]', False),
    ],
)
def test_a_branch_is_seen_anywhere_in_an_address(script: str, *, found: bool) -> None:
    """Over several lines too, but not in a remark."""
    assert names_a_branch(script) is found


def test_no_script_asks_for_a_file_on_another_branch() -> None:
    """Every script that reads a file from GitHub gets main's copy.

    A script that needs ?ref= is listed here with its reason. One that shows a
    pull request's copy to a person must treat it as words from outside.
    """
    folder = ROOT / "plugin" / "scripts"
    allowed = {
        # It names the newest commit of main, so that several files match each other.
        "goblin/status/files.py",
        # It compares lists of packages by commit, and takes nothing from them as rules.
        "goblin/scans/approve.py",
        # It compares the settings at two commits, and follows neither.
        "goblin/gate/check_settings.py",
    }

    found = {
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*.py")
        if names_a_branch(path.read_text(encoding="utf-8"))
    }

    assert found == allowed


@pytest.mark.parametrize(
    "answer, code, out, err",
    [
        (held("Wait for a yes."), 0, "Wait for a yes.\n", ""),
        (Answer(404), 1, "", "isn't on the main branch"),
        (Answer(500), 3, "", "GitHub answered 500"),
    ],
    ids=["there", "missing", "broken"],
)
def test_the_command_prints_mains_copy(
    fake: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    answer: Answer,
    code: int,
    out: str,
    err: str,
) -> None:
    """A skill reads the rules from what it prints."""
    fake.on("GET", REPO, Answer(body=FACTS))
    fake.on("GET", RULES, answer)
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    monkeypatch.setattr(safety, "API", fake.url)

    assert safety.main(["rules", "o/r", "docs/rules.md"]) == code

    streams = capsys.readouterr()
    assert streams.out == out
    assert err in streams.err


def test_the_command_needs_a_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without one, nothing was read."""
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    assert safety.main(["rules", "o/r", "docs/rules.md"]) == 3
    assert "Set GH_TOKEN first" in capsys.readouterr().err
