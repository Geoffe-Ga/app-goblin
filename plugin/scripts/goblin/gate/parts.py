"""What the gate asks each merge rule, and what a rule answers."""

from collections.abc import Callable
from typing import NamedTuple

from goblin.github.client import Client

YES, NO, NOT_CHECKED = "yes", "no", "not checked"


class PullRequest(NamedTuple):
    """The pull request to judge, at one exact commit."""

    repo: str
    number: int
    commit: str


class Answer(NamedTuple):
    """What one rule says. Anything but a yes stops the merge."""

    answer: str
    reason: str


Rule = Callable[[Client, PullRequest], Answer]
