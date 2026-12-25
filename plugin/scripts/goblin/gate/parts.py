"""What the gate asks each merge rule, and what a rule answers."""

from collections.abc import Callable
from typing import Any, NamedTuple

from goblin.github.client import Client, HelperError
from goblin.github.pulls import read_pull

YES, NO, NOT_CHECKED = "yes", "no", "not checked"


class PullRequest(NamedTuple):
    """The pull request to judge, at one exact commit.

    The text is its title and its description, read once, so every rule goes by the
    same words. The message is the person's yes to the epic, which the caller read in
    chat.
    """

    repo: str
    number: int
    commit: str
    text: str = ""
    message: str | None = None


class Answer(NamedTuple):
    """What one rule says. Anything but a yes stops the merge."""

    answer: str
    reason: str


Rule = Callable[[Client, PullRequest], Answer]


class MovedOnError(HelperError):
    """What a rule read is about another commit."""

    def __init__(self) -> None:
        """Say what to do."""
        super().__init__("It got a new commit while this looked. Run it again.")


def read_now(client: Client, pull: PullRequest) -> dict[str, Any]:
    """Return the pull request as it stands, if it's still at the same commit.

    Raises:
        MovedOnError: Somebody pushed.
    """
    found = read_pull(client, pull.repo, pull.number)
    if found["commit"] != pull.commit:
        raise MovedOnError
    return found
