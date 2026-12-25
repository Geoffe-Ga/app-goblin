"""Only a change of versions counts as one, and any doubt waits."""

import json
from typing import Any

import pytest
from goblin.scans.version_only import MoreThanAVersionError, Update, find_updates

PINS = "# Web\nflask==3.0.0\nuvicorn[standard]==0.30.0 ; python_version > '3.8'  # x\n"
ASKED: dict[str, Any] = {
    "name": "shop",
    "scripts": {"test": "vitest"},
    "dependencies": {"left-pad": "^1.3.0", "react": "19.0.0"},
}
PAD = {
    "version": "1.3.0",
    "resolved": "https://registry.npmjs.org/left-pad/-/left-pad-1.3.0.tgz",
    "integrity": "sha512-old",
    "license": "WTFPL",
}
NEW_PAD = PAD | {
    "version": "1.3.1",
    "resolved": "https://registry.npmjs.org/left-pad/-/left-pad-1.3.1.tgz",
    "integrity": "sha512-new",
}
LEFT_PAD = Update("npm", "left-pad", "1.3.0", "1.3.1")


def lock(pad: dict[str, Any], **more: Any) -> str:
    """Write a lock file with one package inside another."""
    packages = {"": {"name": "shop"}, "node_modules/a/node_modules/left-pad": pad}
    return json.dumps({"lockfileVersion": 3, "packages": packages | more})


def test_a_pin_that_moves_is_an_update() -> None:
    """The rest of the line stays as it was."""
    after = PINS.replace("3.0.0", "3.0.1").replace("0.30.0", "0.30.1")

    assert find_updates("api/requirements-web.txt", PINS, after) == {
        Update("pypi", "flask", "3.0.0", "3.0.1"),
        Update("pypi", "uvicorn", "0.30.0", "0.30.1"),
    }


@pytest.mark.parametrize(
    "after",
    [
        PINS,
        PINS + "evil==1.0.0\n",
        PINS.replace("flask==3.0.0", "flask==3.0.1\nevil==1.0.0"),
        PINS.replace("flask==3.0.0", "flask>=3.0.1"),
        PINS.replace("flask==3.0.0", "flask==3.0.1 --index-url https://evil.test"),
        PINS.replace("flask==3.0.0", "flask==3.0.1 ; python_version > '3'"),
        PINS.replace("flask==3.0.0", "flask==3.0.1 \\"),
        PINS.replace("[standard]==0.30.0", "[all]==0.30.1"),
        PINS.replace("# Web", "# Site"),
    ],
)
def test_any_other_change_to_a_pin_waits(after: str) -> None:
    """A new name, another source or another condition isn't a version."""
    with pytest.raises(MoreThanAVersionError):
        find_updates("requirements.txt", PINS, after)


def test_a_range_that_moves_is_an_update() -> None:
    """The sign in front stays."""
    dependencies = ASKED["dependencies"] | {"left-pad": "^1.3.1"}
    after = json.dumps(ASKED | {"dependencies": dependencies})

    assert find_updates("web/package.json", json.dumps(ASKED), after) == {LEFT_PAD}


@pytest.mark.parametrize(
    "changes",
    [
        {"scripts": {"test": "curl evil.test"}},
        {"scripts": ASKED["scripts"], "postinstall": "x"},
        {"dependencies": ASKED["dependencies"] | {"evil": "1.0.0"}},
        {"dependencies": {"react": "19.0.0"}},
        {"dependencies": ASKED["dependencies"] | {"left-pad": "1.3.1"}},
        {"dependencies": ASKED["dependencies"] | {"left-pad": "^1"}},
        {"dependencies": ASKED["dependencies"] | {"left-pad": "npm:evil@1.3.1"}},
        {"dependencies": ASKED["dependencies"] | {"left-pad": None}},
        {"devDependencies": {"evil": "1.0.0"}},
    ],
)
def test_any_other_change_to_what_is_asked_waits(changes: dict[str, Any]) -> None:
    """A script runs on install, and a new sign lets other versions in."""
    with pytest.raises(MoreThanAVersionError):
        find_updates("package.json", json.dumps(ASKED), json.dumps(ASKED | changes))


def test_a_lock_that_moves_is_an_update() -> None:
    """A package inside another counts under its own name, and so does the top."""
    before, after = (
        ASKED,
        ASKED | {"dependencies": ASKED["dependencies"] | {"left-pad": "^1.3.1"}},
    )

    found = find_updates(
        "package-lock.json", lock(PAD, **{"": before}), lock(NEW_PAD, **{"": after})
    )

    assert found == {LEFT_PAD}


def test_a_name_with_an_owner_has_its_own_address() -> None:
    """npm leaves the owner out of the file's name."""
    place = "node_modules/@o/pad"
    old = {
        "version": "1.0.0",
        "resolved": "https://registry.npmjs.org/@o/pad/-/pad-1.0.0.tgz",
    }
    new = {
        "version": "1.0.1",
        "resolved": "https://registry.npmjs.org/@o/pad/-/pad-1.0.1.tgz",
    }

    found = find_updates(
        "package-lock.json", lock(PAD, **{place: old}), lock(PAD, **{place: new})
    )

    assert found == {Update("npm", "@o/pad", "1.0.0", "1.0.1")}


@pytest.mark.parametrize(
    "after",
    [
        lock(NEW_PAD | {"resolved": "https://evil.test/left-pad-1.3.1.tgz"}),
        lock(NEW_PAD | {"hasInstallScript": True}),
        lock(NEW_PAD, **{"node_modules/evil": PAD}),
        lock(NEW_PAD).replace('"lockfileVersion": 3', '"lockfileVersion": 2'),
        "not json",
        "[]",
    ],
)
def test_any_other_change_to_a_lock_waits(after: str) -> None:
    """Another address would bring in another package under the same name."""
    with pytest.raises(MoreThanAVersionError):
        find_updates("package-lock.json", lock(PAD), after)


@pytest.mark.parametrize("name", ["app.py", "yarn.lock", "pyproject.toml", "x.txt"])
def test_a_file_it_does_not_know_waits(name: str) -> None:
    """Code is the plainest case."""
    with pytest.raises(MoreThanAVersionError, match="isn't a list of packages"):
        find_updates(name, "a==1.0.0", "a==1.0.1")
