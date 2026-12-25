"""Read which version of each package an app installs, from its own files."""

import json
import re
import tomllib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from goblin.rescue.files import App, Place
from goblin.rescue.parts import REQUIREMENTS
from goblin.safety.registries import NPM, REGISTRIES

# One version and no other, which is what a check for published holes needs.
PINNED = re.compile(
    r"\s*([A-Za-z0-9][\w.-]*)\s*(?:\[[^\]]*\])?\s*==\s*([^\s;#,]+)\s*(?:[;#\\].*)?"
)
# A Python package that comes from an address or a folder.
FROM_ADDRESS = re.compile(r"\s*([A-Za-z0-9][\w.-]*)\s*(?:\[[^\]]*\])?\s*@\s*\S+")
# The same for npm: a repo, a file, an address or another package's name.
NOT_FROM_NPM = re.compile(r"[a-z+]+:|[\w.-]+/")
# Another name for a package that is on npm, like npm:glaze@1.0.0.
ALIAS = re.compile(r"npm:(@?[^@]+)(?:@(.*))?")
# How a registry of any company hands out a package: .../name/-/name-1.0.0.tgz
FROM_MIRROR = re.compile(r"https?://\S+/-/\S+\.tgz")
PYTHON_LOCKS = frozenset({"poetry.lock", "uv.lock", "pdm.lock"})


@dataclass
class Versions:
    """What the files of one language say about versions."""

    # Each package with its versions, and one place for each.
    installed: dict[str, dict[str, Place]] = field(default_factory=dict)
    # Packages that come from somewhere other than the registry.
    elsewhere: set[str] = field(default_factory=set)
    # The real name behind each name that the app gave a package of its own.
    aliases: dict[str, str] = field(default_factory=dict)
    # Packages that a company's own copy of the registry hands out.
    mirrored: set[str] = field(default_factory=set)
    # Packages that only the person building the app runs.
    tools: set[str] = field(default_factory=set)

    def add(self, registry: str, name: str, version: object, place: Place) -> None:
        """Note a version, if both it and the name are ones a registry could have."""
        known = REGISTRIES[registry]
        if known.names.fullmatch(name) and known.versions.fullmatch(str(version)):
            self.installed.setdefault(name, {}).setdefault(str(version), place)


def tidy(name: str) -> str:
    """Write a Python package's name the one way that PyPI compares it."""
    return re.sub(r"[-_.]+", "-", name).lower()


def read_npm(app: App) -> Versions:
    """Read package.json and package-lock.json."""
    found = Versions()
    for place, held in _read_files(app, {"package-lock.json"}, json.loads):
        for path, package in _part(held, "packages").items():
            _, inside, name = path.rpartition("node_modules/")
            if inside and isinstance(package, dict) and not package.get("link"):
                # An alias has the real package's name inside it.
                _note_locked(found, str(package.get("name", name)), package, place)
    locked = found.installed.keys() | found.tools | found.mirrored
    for place, held in _read_files(app, {"package.json"}, json.loads):
        tools = _real_names(found, _part(held, "devDependencies"))
        found.tools |= tools.keys()
        wanted = _part(held, "dependencies") | _part(held, "optionalDependencies")
        for name, version in _real_names(found, wanted).items():
            if NOT_FROM_NPM.match(str(version)):
                found.elsewhere.add(name)
            elif name not in locked:
                found.add("npm", name, version, place)
    return found


def read_pypi(app: App) -> Versions:
    """Read each requirements file and the lock files that name their packages."""
    found = Versions()
    for path, text in app.texts.items():
        if REQUIREMENTS.fullmatch(PurePosixPath(path).name):
            for number, line in enumerate(text.splitlines(), 1):
                if match := PINNED.fullmatch(line):
                    place = Place(path, f", line {number}")
                    found.add("pypi", tidy(match[1]), match[2], place)
                elif match := FROM_ADDRESS.match(line):
                    found.elsewhere.add(tidy(match[1]))
    for place, held in _read_files(app, PYTHON_LOCKS, tomllib.loads):
        packages = held.get("package")
        for package in packages if isinstance(packages, list) else []:
            if isinstance(package, dict):
                name = tidy(str(package.get("name")))
                found.add("pypi", name, package.get("version"), place)
    return found


def _real_names(found: Versions, wanted: dict[str, Any]) -> dict[str, Any]:
    """Put each package's real name and version in place of an alias."""
    real = {}
    for name, version in wanted.items():
        if alias := ALIAS.fullmatch(str(version)):
            found.aliases[name] = alias[1]
            real[alias[1]] = alias[2] or ""
        else:
            real[name] = version
    return real


def _note_locked(
    found: Versions, name: str, package: dict[str, Any], place: Place
) -> None:
    """Note one entry of package-lock.json."""
    source = str(package.get("resolved", NPM))
    if FROM_MIRROR.match(source) and not source.startswith(f"{NPM}/"):
        found.mirrored.add(name)
    elif not source.startswith(NPM):
        found.elsewhere.add(name)
    elif package.get("dev"):
        found.tools.add(name)
    else:
        found.add("npm", name, package.get("version"), place)


def _read_files(
    app: App, names: set[str] | frozenset[str], reader: Callable[[str], Any]
) -> Iterator[tuple[Place, dict[str, Any]]]:
    """Return what each file with one of these names holds, if it can be read."""
    for path, text in app.texts.items():
        if PurePosixPath(path).name in names:
            try:
                held = reader(text)
            except (ValueError, RecursionError):
                continue
            if isinstance(held, dict):
                yield Place(path), held


def _part(held: dict[str, Any], name: str) -> dict[str, Any]:
    """Return one named part, or nothing when it isn't what it should be."""
    part = held.get(name)
    return part if isinstance(part, dict) else {}
