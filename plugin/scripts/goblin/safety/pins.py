"""Check that workflows pin each outside action to one exact commit.

A tag like v7 can be moved to other code tomorrow, and that code would run with
the repo's keys. A commit can't change. The version stands beside it, so that a
person can read what it is.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from goblin.safety.workflow_reader import Mapping, Node, Scalar, Sequence, read_workflow

OWN = re.compile(r"\./")
EXACT = re.compile(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}|docker://\S+@sha256:[0-9a-f]{64}")
VERSION_BESIDE = re.compile(r"\s#\s*v?\d+(?:\.\d+)*\s*$")

NOT_EXACT = "this action isn't pinned to a full commit"
NO_VERSION = "the version is missing beside this action's commit"


@dataclass(frozen=True)
class Unpinned:
    """One action that could change under the owner's feet."""

    line: int
    reason: str


def outside_actions(node: Node) -> Iterator[Scalar]:
    """Return each action that a workflow gets from somewhere else."""
    if isinstance(node, Sequence):
        for item in node.items:
            yield from outside_actions(item)
    if isinstance(node, Mapping):
        for name, item in node.items.items():
            if name != "uses" or not isinstance(item, Scalar):
                yield from outside_actions(item)
            elif not OWN.match(item.text):
                yield item


def find_unpinned(text: str) -> Iterator[Unpinned]:
    """Name each outside action in a workflow that isn't pinned.

    Raises:
        UnreadableError: The workflow can't be read, so nothing was checked.
    """
    lines = text.split("\n")
    for action in outside_actions(read_workflow(text)):
        if not EXACT.fullmatch(action.text):
            yield Unpinned(action.line, NOT_EXACT)
        elif not VERSION_BESIDE.search(lines[action.line - 1]):
            yield Unpinned(action.line, NO_VERSION)
