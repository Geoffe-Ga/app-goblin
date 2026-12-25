"""Read a long list from GitHub completely, or fail."""

import json
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode

from goblin.github.client import Client, GitHubError, HelperError, Reply, pick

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


def read_all(
    client: Client, path: str, inside: str | None = None, **query: str
) -> list[Any]:
    """Return every item of a list, by asking for pages until one is empty.

    A short page isn't the end, because GitHub may leave items out of a page.

    Args:
        client: Sends the requests.
        path: Where the list is.
        inside: The part of the answer that holds the list, when GitHub sends
            an object with a count around it.
        query: Anything else to ask for.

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
        items, total = _items(reply, inside)
        if not items and more_promised:
            raise IncompleteListError(path, f"page {number} is missing")
        if not items and total not in (None, len(found)):
            problem = f"GitHub counts {total} items and sent {len(found)}"
            raise IncompleteListError(path, problem)
        if not items:
            return list(found.values())
        expected = len(found) + len(items)
        found |= {_identity(item): item for item in items}
        if len(found) < expected:
            raise IncompleteListError(path, f"page {number} repeats an item")
        more_promised = bool(SAYS_MORE.search(reply.headers.get("Link", "")))


def find_first(
    client: Client, path: str, fits: Callable[[Any], bool], **query: str
) -> Any | None:
    """Return the first item of a list that fits, and read no further than that.

    Args:
        client: Sends the requests.
        path: Where the list is.
        fits: Says whether an item is the one.
        query: Anything else to ask for, like the order.

    Raises:
        GitHubError: A page couldn't be read.
        IncompleteListError: A page is missing.
    """
    more_promised = False
    number = 0
    while True:
        number += 1
        asked = urlencode(query | {"per_page": str(PAGE_SIZE), "page": str(number)})
        reply = client.send("GET", f"{path}?{asked}")
        items, _ = _items(reply, None)
        if not items and more_promised:
            raise IncompleteListError(path, f"page {number} is missing")
        found = [item for item in items if fits(item)]
        if found or not items:
            return found[0] if found else None
        more_promised = bool(SAYS_MORE.search(reply.headers.get("Link", "")))


def _items(reply: Reply, inside: str | None) -> tuple[list[Any], int | None]:
    """Return the items on one page, and how many GitHub counts in all."""
    items, total = reply.json(), None
    if inside:
        items, total = pick(items, inside, "total_count").values()
    if not isinstance(items, list):
        raise GitHubError(reply.status, "not a list")
    return items, total


def _identity(item: Any) -> str:
    """Return what stays the same about an item when somebody edits it."""
    has_id = isinstance(item, dict) and "id" in item
    return json.dumps(item["id"] if has_id else item, sort_keys=True)
