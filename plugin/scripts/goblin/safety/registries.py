"""Ask PyPI and npm about one version of one package."""

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from http.client import HTTPException
from typing import Any
from urllib.parse import quote as escape

PYPI = "https://pypi.org/pypi"
NPM = "https://registry.npmjs.org"
TIMEOUT_SECONDS = 60
NOT_FOUND = 404

# Asks one address, and returns its JSON, or None when there's no such page.
Fetch = Callable[..., Any]

# The end of a range of affected versions, like <2.0.1 or <=2.0.0.
UP_TO = re.compile(r"<(=?)\s*(\d+)\.(\d+)\.(\d+)(?=$|\s)")

REFUSED = "it answered {}"
SILENT = "it gave no answer"
UNREADABLE = "its answer can't be read"


class NoAnswerError(Exception):
    """A registry couldn't be asked, or its answer makes no sense."""


class NoSuchVersionError(Exception):
    """The package is there, and this version of it isn't."""

    def __init__(self, newest: str) -> None:
        """Keep the newest version, which is still the registry's own words."""
        self.newest = newest
        super().__init__("no such version")


@dataclass(frozen=True)
class Release:
    """What a registry says about one version."""

    published: datetime | None
    withdrawn: bool
    about: str


@dataclass(frozen=True)
class Registry:
    """How one registry names, pins and describes its packages."""

    label: str
    names: re.Pattern[str]
    versions: re.Pattern[str]
    pin: str
    find: Callable[[str, str, Fetch], Release | None]
    fixes: Callable[[str, str, str, Fetch], bool]


def fetch_json(url: str, body: object = None) -> Any:
    """Return the JSON at an address, or None when there's no such page.

    Raises:
        NoAnswerError: The registry refused, didn't answer or didn't send JSON.
    """
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "app-goblin"}
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.build_opener().open(
            request, timeout=TIMEOUT_SECONDS
        ) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        with error:
            if error.code == NOT_FOUND:
                return None
            raise NoAnswerError(REFUSED.format(error.code)) from error
    except (OSError, HTTPException) as error:
        raise NoAnswerError(SILENT) from error
    except ValueError as error:
        raise NoAnswerError(UNREADABLE) from error


def find_on_pypi(name: str, version: str, fetch: Fetch) -> Release | None:
    """Read one version from PyPI, or None when there's no such package."""
    page = fetch(f"{PYPI}/{name}/{version}/json")
    if page is None:
        project = fetch(f"{PYPI}/{name}/json")
        if project is None:
            return None
        raise NoSuchVersionError(project["info"]["version"])
    # A file can be added to an old version later, so the last one counts.
    times = [
        datetime.fromisoformat(file["upload_time_iso_8601"]) for file in page["urls"]
    ]
    return Release(
        published=max(times, default=None),
        withdrawn=bool(page["info"].get("yanked")),
        about=page["info"].get("summary") or "",
    )


def fixes_on_pypi(name: str, version: str, old: str, fetch: Fetch) -> bool:
    """Say whether PyPI names this version as the fix for a warning in the old one."""
    page = fetch(f"{PYPI}/{name}/{old}/json") or {"vulnerabilities": []}
    return any(
        version in warning["fixed_in"] and not warning.get("withdrawn")
        for warning in page["vulnerabilities"]
    )


def find_on_npm(name: str, version: str, fetch: Fetch) -> Release | None:
    """Read one version from npm, or None when there's no such package."""
    page = fetch(f"{NPM}/{escape(name, safe='@')}")
    if page is None:
        return None
    details = page.get("versions", {}).get(version)
    if details is None:
        raise NoSuchVersionError(page.get("dist-tags", {}).get("latest", ""))
    published = page["time"].get(version)
    return Release(
        published=datetime.fromisoformat(published) if published else None,
        withdrawn=bool(details.get("deprecated")),
        about=page.get("description") or "",
    )


def first_unaffected(affected: str) -> set[str]:
    """Return the versions just past each range in an npm warning."""
    return {
        f"{major}.{minor}.{int(patch) + (1 if included else 0)}"
        for included, major, minor, patch in UP_TO.findall(affected)
    }


def fixes_on_npm(name: str, version: str, old: str, fetch: Fetch) -> bool:
    """Say whether this version is the first past a warning in the old one."""
    address = f"{NPM}/-/npm/v1/security/advisories/bulk"
    warnings = (fetch(address, {name: [old]}) or {}).get(name, [])
    return any(
        version in first_unaffected(warning["vulnerable_versions"])
        for warning in warnings
    )


REGISTRIES = {
    "pypi": Registry(
        label="PyPI",
        names=re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"),
        versions=re.compile(
            r"(?:\d+!)?\d+(?:\.\d+)*(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?"
        ),
        pin="{name}=={version}",
        find=find_on_pypi,
        fixes=fixes_on_pypi,
    ),
    "npm": Registry(
        label="npm",
        names=re.compile(r"(?:@[a-z0-9~-][a-z0-9._~-]*/)?[a-z0-9~-][a-z0-9._~-]*"),
        versions=re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?"),
        pin="npm install --save-exact {name}@{version}",
        find=find_on_npm,
        fixes=fixes_on_npm,
    ),
}
