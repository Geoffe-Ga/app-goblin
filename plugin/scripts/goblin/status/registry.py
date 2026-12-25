"""Keep the list of a person's apps, in a private repo of their own.

A label on each app wouldn't do, because a repo that can't be read can't show it.
"""

import base64
import json
from http import HTTPStatus
from typing import Any

from goblin.github.client import Client, GitHubError, HelperError, pick
from goblin.github.repo import NAME, OutOfReachError, look_at_repo

LIST_REPO = "app-goblin-apps"
LIST_FILE = "apps.json"
ABOUT = "The apps that App Goblin looks after. Keep this repo private."


class ListOutOfReachError(HelperError):
    """The list isn't there, or this key can't see it. GitHub won't say which."""

    exit_code = 3

    def __init__(self, home: str) -> None:
        """Say where the list belongs."""
        super().__init__(
            f"Can't reach {home}, the private repo for the list of apps. If it's "
            "there, give this session access to it and run this again."
        )


class PublicListError(HelperError):
    """Anyone could read the list."""

    def __init__(self, home: str) -> None:
        """Say how to hide it."""
        super().__init__(
            f"{home} is public, so the list of apps isn't safe there. Make the repo "
            "private in its settings on GitHub, and run this again."
        )


class DamagedListError(HelperError):
    """The list doesn't hold what it should, so nothing is read or saved."""

    def __init__(self, home: str) -> None:
        """Say what can be done, because writing over it could lose an app."""
        super().__init__(
            f"{LIST_FILE} in {home} is damaged. Bring back an earlier version from "
            "its history on GitHub, or delete it and add each app again."
        )


def read_apps(client: Client) -> list[str]:
    """Return the repo of every app on the list, as owner/name.

    Raises:
        ListOutOfReachError: There's no list, or no access to it.
        PublicListError: The repo with the list isn't private.
        DamagedListError: The list can't be understood.
        GitHubError: GitHub failed in another way.
    """
    home = _home(client)
    _open(client, home)
    entries, _ = _read(client, home)
    return [entry["repo"] for entry in entries]


def add_app(client: Client, app: str) -> dict[str, Any]:
    """Put an app on the list, and make the list when there isn't one.

    Args:
        client: Sends the requests.
        app: The app's repo as owner/name.

    Raises:
        OutOfReachError: There's no such app, or no access to it.
        ListOutOfReachError: The list is there, but there's no access to it.
        PublicListError: The repo with the list isn't private.
        DamagedListError: The list can't be understood.
        GitHubError: GitHub failed in another way.
    """
    # GitHub's own spelling, because it doesn't care about capitals.
    name = look_at_repo(client, app)["repo"]
    home = _home(client)
    _open_or_make(client, home)
    entries, version = _read(client, home)
    is_new = name.lower() not in {entry["repo"].lower() for entry in entries}
    if is_new:
        _save(client, home, [*entries, {"repo": name}], version)
    return {"app": name, "list": home, "added": is_new}


def _home(client: Client) -> str:
    """Return the repo that holds the list, in the account the key belongs to."""
    login = pick(client.request("GET", "/user"), "login")["login"]
    return f"{login}/{LIST_REPO}"


def _open(client: Client, home: str) -> None:
    """Make sure that the list's repo can be reached, and that it's private."""
    try:
        facts = look_at_repo(client, home)
    except OutOfReachError as error:
        raise ListOutOfReachError(home) from error
    if facts["private"] is not True:
        raise PublicListError(home)


def _open_or_make(client: Client, home: str) -> None:
    """Do the same, and make the repo when it's missing."""
    try:
        _open(client, home)
    except ListOutOfReachError:
        _make(client, home)
        # In Duet, a session has no access to a new repo until it asks for it.
        _open(client, home)


def _make(client: Client, home: str) -> None:
    """Make the private repo for the list."""
    wanted = {
        "name": LIST_REPO,
        "description": ABOUT,
        "private": True,
        "auto_init": True,
    }
    try:
        client.request("POST", "/user/repos", wanted)
    except GitHubError as error:
        # The name is taken, so the list is there and this key can't see it.
        if error.status == HTTPStatus.UNPROCESSABLE_ENTITY:
            raise ListOutOfReachError(home) from error
        raise


def _read(client: Client, home: str) -> tuple[list[dict[str, Any]], str | None]:
    """Return what the list holds, and the version that a change has to name."""
    try:
        found = client.request("GET", _address(home))
    except GitHubError as error:
        # The repo was reached a moment ago, so only the file is missing.
        if error.status == HTTPStatus.NOT_FOUND:
            return [], None
        raise
    file = pick(found, "content", "sha")
    entries = _understand(file["content"])
    if entries is None:
        raise DamagedListError(home)
    return entries, file["sha"]


def _understand(content: Any) -> list[dict[str, Any]] | None:
    """Return the entries in the list, or None when any part of it is wrong."""
    try:
        entries = json.loads(base64.b64decode(content))["apps"]
        is_sound = all(NAME.fullmatch(entry["repo"]) for entry in entries)
    except (KeyError, TypeError, ValueError, RecursionError):
        return None
    return entries if is_sound and isinstance(entries, list) else None


def _save(
    client: Client, home: str, entries: list[dict[str, Any]], version: str | None
) -> None:
    """Save the list. GitHub refuses when someone else changed it meanwhile."""
    text = json.dumps({"apps": entries}, indent=2) + "\n"
    change = {
        "message": f"Add {entries[-1]['repo']}",
        "content": base64.b64encode(text.encode()).decode(),
    }
    if version:
        change["sha"] = version
    client.request("PUT", _address(home), change)


def _address(home: str) -> str:
    """Return where the list is."""
    return f"/repos/{home}/contents/{LIST_FILE}"
