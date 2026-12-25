"""Read a long list from GitHub completely, or fail."""

import json
import re
from typing import Any
from urllib.parse import urlencode

from goblin.github.client import Client, GitHubError, HelperError, Reply

PAGE_SIZE = 100
SAYS_MORE = re.compile(r'rel="next"')


class IncompleteListError(HelperError):
    """Part of a list is missing or came twice, so none of it can be used."""

    def __init__(self, path: str, problem: str) -> None:
        """Say which list, and what's wrong with it."""
        super().__init__(
            f"The list at {path} isn't complete: {problem}. "
            "Nothing was used from it. Run this again."
        )


def read_all(client: Client, path: str, **query: str) -> list[Any]:
    """Return every item of a list, by asking for pages until one is empty.

    A short page isn't the end, because GitHub may leave items out of a page.

    Raises:
        GitHubError: A page couldn't be read.
        IncompleteListError: A page is missing, or an item came twice.
    """
    found: dict[str, Any] = {}
    more_promised = False
    number = 0
    while True:
        number += 1
        asked = urlencode(query | {"per_page": str(PAGE_SIZE), "page": str(number)})
        reply = client.send("GET", f"{path}?{asked}")
        items = _items(reply)
        if not items and more_promised:
            raise IncompleteListError(path, f"page {number} is missing")
        if not items:
            return list(found.values())
        expected = len(found) + len(items)
        found |= {_identity(item): item for item in items}
        if len(found) < expected:
            raise IncompleteListError(path, f"page {number} repeats an item")
        more_promised = bool(SAYS_MORE.search(reply.headers.get("Link", "")))


def _items(reply: Reply) -> list[Any]:
    """Return the items on one page."""
    items = reply.json()
    if not isinstance(items, list):
        raise GitHubError(reply.status, "not a list")
    return items


def _identity(item: Any) -> str:
    """Return what stays the same about an item when somebody edits it."""
    has_id = isinstance(item, dict) and "id" in item
    return json.dumps(item["id"] if has_id else item, sort_keys=True)
