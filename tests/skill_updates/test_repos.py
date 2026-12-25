"""Only the owner's own repos can ask for skill updates."""

import json
from pathlib import Path
from typing import Any

import pytest
from skill_updates.repos import Listed, ListError, read_repos
from sync_skills import ROOT, Lock, read_lock

LOCK = Lock(
    source="https://github.com/Someone/skills",
    commit="ab" * 20,
    skills={"alpha": {}},
    left_out=["beta"],
)


def read(folder: Path, content: Any) -> list[Listed]:
    """Read a list that holds this."""
    path = folder / "repos.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    return read_repos(LOCK, path)


def test_the_list_here_can_be_used() -> None:
    """A bad entry fails the build, long before an update runs."""
    lock = read_lock(ROOT / "plugin" / "skills.lock.json")

    assert all(each.skills for each in read_repos(lock))


def test_reads_each_repo_with_its_skills(tmp_path: Path) -> None:
    """A skill that isn't bundled can be asked for too."""
    found = read(
        tmp_path,
        [
            {"repo": "Someone/one", "skills": ["beta", "alpha"]},
            {"repo": "someone/two.app", "skills": ["alpha"]},
        ],
    )

    assert found == [
        Listed("Someone/one", ("beta", "alpha")),
        Listed("someone/two.app", ("alpha",)),
    ]


@pytest.mark.parametrize("repo", ["Else/one", "Someone-else/one", "Some/one"])
def test_refuses_a_repo_that_belongs_to_someone_else(tmp_path: Path, repo: str) -> None:
    """They choose for themselves when to update the plugin."""
    entries = [
        {"repo": "Someone/one", "skills": ["alpha"]},
        {"repo": repo, "skills": ["alpha"]},
    ]

    with pytest.raises(ListError, match=f"^{repo} isn't one of Someone's repos. Oth"):
        read(tmp_path, entries)


SHAPE = 'Each entry needs a "repo", and "skills" with at least one name.'


@pytest.mark.parametrize(
    "content, problem",
    [
        ({}, f"repos.json needs to be a list. {SHAPE}"),
        (["x"], f"'x' can't be read. {SHAPE}"),
        ([{"repo": "Someone/one"}], "{'repo': 'Someone/one'} can't be read. " + SHAPE),
        (
            [{"repo": "Someone/one", "skills": ["alpha"], "x": 1}],
            "{'repo': 'Someone/one', 'skills': ['alpha'], 'x': 1} can't be read. "
            + SHAPE,
        ),
        (
            [{"repo": "Someone/one/..", "skills": ["alpha"]}],
            "'Someone/one/..' isn't a repo. Write it as owner/name.",
        ),
        (
            [{"repo": 1, "skills": ["alpha"]}],
            "1 isn't a repo. Write it as owner/name.",
        ),
        (
            [{"repo": "Someone/one", "skills": []}],
            f"Someone/one can't be read. {SHAPE}",
        ),
        (
            [{"repo": "Someone/one", "skills": "alpha"}],
            f"Someone/one can't be read. {SHAPE}",
        ),
        (
            [{"repo": "Someone/one", "skills": [["alpha"]]}],
            f"Someone/one can't be read. {SHAPE}",
        ),
        (
            [{"repo": "Someone/one", "skills": ["alpha", "zeta", "gamma"]}],
            "Someone/one asks for 'gamma', which isn't a skill.",
        ),
        (
            [{"repo": "Someone/one", "skills": ["beta", "alpha", "beta"]}],
            "Someone/one asks for beta twice.",
        ),
        (
            [
                {"repo": "Someone/one", "skills": ["alpha"]},
                {"repo": "someone/One", "skills": ["beta"]},
            ],
            "someone/one is on the list twice.",
        ),
    ],
)
def test_one_bad_entry_refuses_the_whole_list(
    tmp_path: Path, content: Any, problem: str
) -> None:
    """It says which entry, and what's wrong with it."""
    with pytest.raises(ListError) as refusal:
        read(tmp_path, content)

    assert str(refusal.value) == problem


@pytest.mark.parametrize("content", [None, "{"])
def test_says_when_the_list_cannot_be_read(tmp_path: Path, content: str | None) -> None:
    """A missing file isn't an empty list."""
    path = tmp_path / "repos.json"
    if content:
        path.write_text(content, encoding="utf-8")

    with pytest.raises(ListError, match=r"^Can't read repos\.json: "):
        read_repos(LOCK, path)
