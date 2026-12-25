"""A yes to a new package is no yes to a weaker check in the same file."""

import base64

import pytest
from goblin.gate.parts import NO, YES
from goblin.gate.risk import leaves_the_gate_alone
from goblin.github.client import Client, GitHubError

from tests.gate.pull import BASE, COMMIT, PATH, PULL, set_pull
from tests.github.fake import Answer, FakeGitHub, set_pages

START = "cd" * 20
PYPROJECT = """\
[project]
name = "shop"
version = "1.0.0"
dependencies = ["flask==3.0.0"]

[tool.coverage.report]
fail_under = 90

[tool.mypy]
strict = true
"""
PACKAGE = """\
{"name": "shop", "version": "1.0.0",
 "scripts": {"test": "vitest run"}, "dependencies": {"vue": "3.5.0"}}
"""


def set_file(
    fake: FakeGitHub, name: str, before: str, after: str, status: str = "modified"
) -> Client:
    """Answer with a pull request that changes one file."""
    changed = {"filename": name, "status": status, "sha": "12" * 20}
    counts = {"additions": 1, "deletions": 1, "patch": "-old\n+new"}
    set_pages(fake, f"{PATH}/files", [changed | counts])
    compared = {"merge_base_commit": {"sha": START}}
    path = f"/repos/o/r/compare/{BASE}...{COMMIT}"
    fake.on("GET", path, Answer(body=compared))
    for commit, text in ((START, before), (COMMIT, after)):
        held = {"content": base64.b64encode(text.encode()).decode()}
        path = f"/repos/o/r/contents/{name}?ref={commit}"
        fake.on("GET", path, Answer(body=held))
    return set_pull(fake)


@pytest.mark.parametrize(
    "name, before, old, new",
    [
        ("pyproject.toml", PYPROJECT, "flask==3.0.0", "flask==3.0.1"),
        ("pyproject.toml", PYPROJECT, '"flask==3.0.0"', '"flask", "redis"'),
        ("api/pyproject.toml", PYPROJECT, "1.0.0", "1.1.0"),
        ("pyproject.toml", PYPROJECT, "[tool.mypy]", "# Be strict.\n[tool.mypy]"),
        (
            *("pyproject.toml", PYPROJECT, "[tool.mypy]"),
            '[dependency-groups]\ndev = ["ruff"]\n[tool.mypy]',
        ),
        ("package.json", PACKAGE, "3.5.0", "3.5.1"),
        ("web/package.json", PACKAGE, "}}", '}, "devDependencies": {"ky": "1.0.0"}}'),
    ],
)
def test_a_change_to_the_packages_leaves_the_checks_alone(
    fake: FakeGitHub, name: str, before: str, old: str, new: str
) -> None:
    """Rule 5 looks at the packages, so this rule doesn't have to."""
    client = set_file(fake, name, before, before.replace(old, new))

    assert leaves_the_gate_alone(client, PULL).answer == YES


@pytest.mark.parametrize(
    "name, before, old, new",
    [
        ("pyproject.toml", PYPROJECT, "= 90", "= 50"),
        ("api/pyproject.toml", PYPROJECT, "strict = true", "strict = false"),
        # Python takes these two for the same.
        ("pyproject.toml", PYPROJECT, "strict = true", "strict = 1"),
        ("PyProject.toml", PYPROJECT, "= 90", "= 50"),
        ("package.json", PACKAGE, "vitest run", "true"),
        ("package.json", PACKAGE, '"name"', '"jest": {}, "name"'),
        # Nobody can tell what these say.
        ("pyproject.toml", PYPROJECT, "[project]", "[project"),
        ("package.json", PACKAGE, PACKAGE, "[" * 100_000),
        ("package.json", PACKAGE, PACKAGE, "[]"),
    ],
)
def test_a_new_package_does_not_hide_a_changed_setting(
    fake: FakeGitHub, name: str, before: str, old: str, new: str
) -> None:
    """The same change brings a package in and makes a check weaker."""
    after = before.replace(old, new)
    after = after.replace("3.0.0", "3.0.1").replace("3.5.0", "3.5.1")
    client = set_file(fake, name, before, after)

    answer = leaves_the_gate_alone(client, PULL)

    assert answer.answer == NO
    assert answer.reason == f"This waits for the person. It touches {name}."


@pytest.mark.parametrize("status", ["added", "removed", "renamed", "changed"])
def test_a_file_with_nothing_to_compare_waits(fake: FakeGitHub, status: str) -> None:
    """A new one can set its own checks for its folder."""
    client = set_file(fake, "api/pyproject.toml", PYPROJECT, PYPROJECT, status)

    assert leaves_the_gate_alone(client, PULL).answer == NO


def test_a_file_that_github_cannot_show_is_no_yes(fake: FakeGitHub) -> None:
    """The gate calls this "not checked", and that waits too."""
    client = set_file(fake, "package.json", PACKAGE, PACKAGE)
    path = f"/repos/o/r/contents/package.json?ref={COMMIT}"
    fake.on("GET", path, Answer(body={"content": ""}))

    with pytest.raises(GitHubError, match="too big"):
        leaves_the_gate_alone(client, PULL)
