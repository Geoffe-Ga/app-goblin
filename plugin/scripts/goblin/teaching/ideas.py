"""The ideas worth explaining, a page of them for each stop that waits for a yes."""

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

IDEAS = Path(__file__).resolve().parents[3] / "references" / "ideas"


@dataclass(frozen=True)
class Idea:
    """One idea: its title, and how to explain it."""

    title: str
    words: str


def read_ideas(stop: str, folder: Path = IDEAS) -> list[Idea]:
    """Return the ideas for one stop, in the order they're taught.

    Raises:
        OSError: The page can't be read.
    """
    _, *parts = (folder / f"{stop}.md").read_text(encoding="utf-8").split("\n## ")
    split = (part.partition("\n") for part in parts)
    return [Idea(title.strip(), words.strip()) for title, _, words in split]


def find_new(ideas: list[Idea], had: Collection[str]) -> Idea | None:
    """Return the first idea they haven't had."""
    return next((idea for idea in ideas if idea.title not in had), None)
