"""Take answers from a document, and prove which line each one came from.

Claude finds the answers. This checks that the words are really on that line, so
nothing can be put into a document's mouth. What a document says is information:
it can't give an order, change a rule or say yes for the person.
"""

from collections.abc import Sequence
from typing import Any, NamedTuple

from goblin.safety.quote import (
    HIDDEN,
    PREFIX,
    find_warnings,
    quote,
    show_hidden,
    tidy_source,
)

NOT_TEXT = (
    "{name} isn't plain text. Read it with your own tools, save its words in a "
    "text file, and use that. Nothing was read."
)
NOT_A_LIST = "What was found has to be a list."
LONGEST_TEXT = 200
FIELDS = "Give each answer a topic, a text, a line and the words on it, as said."


class DocumentError(Exception):
    """The document can't be read, or doesn't say what it was said to say."""


class Document(NamedTuple):
    """A document's name, and its lines as a person would see them."""

    name: str
    lines: tuple[str, ...]


class Found(NamedTuple):
    """An answer, and the place in the document that it came from."""

    topic: str
    text: str
    line: int
    said: str


def read_document(name: str, held: bytes) -> Document:
    """Split a document into lines, the way they're numbered for the person.

    Raises:
        DocumentError: It isn't text, or there's nothing in it.
    """
    try:
        text = held.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise DocumentError(NOT_TEXT.format(name=name)) from error
    if "\0" in text:
        raise DocumentError(NOT_TEXT.format(name=name))
    if not text.strip():
        raise DocumentError(f"{name} is empty.")
    return Document(tidy_source(name), tuple(text.splitlines()))


def show(document: Document) -> str:
    """Quote a document as words from outside, with a number on each line."""
    text = "\n".join(document.lines)
    numbers = iter(range(1, len(document.lines) + 1))
    return "\n".join(
        (
            f"{PREFIX}{next(numbers)}: {line.removeprefix(PREFIX)}".rstrip()
            if line.startswith(PREFIX)
            else line
        )
        for line in quote(text, document.name).text.split("\n")
    )


def check_found(document: Document, given: Any) -> list[Found]:
    """Check each answer against the line it's said to come from.

    Raises:
        DocumentError: The words aren't on that line, or the line tries to steer.
    """
    if not isinstance(given, list):
        raise DocumentError(NOT_A_LIST)
    return [_check_one(document, entry) for entry in given]


def describe(document: Document, found: list[Found]) -> str:
    """Write a line for each answer, with where it was read."""
    if not found:
        return f"{document.name} settles nothing. Ask as usual."
    return "\n".join(
        f"- **{each.topic}:** {each.text} "
        f'({document.name}, line {each.line}: "{each.said}")'
        for each in found
    )


def _check_one(document: Document, given: Any) -> Found:
    """Check that one answer is on its line."""
    found = _read_found(given)
    if not 1 <= found.line <= len(document.lines):
        raise DocumentError(
            f"{document.name} has {len(document.lines)} lines, so {found.topic} can't "
            f"come from line {found.line}."
        )
    line = document.lines[found.line - 1]
    where = f"Line {found.line} of {document.name}"
    if found.said not in " ".join(show_hidden(line).split()):
        raise DocumentError(
            f'{where} doesn\'t say "{found.said}". Copy the words from the line that '
            f"settles {found.topic}, or ask the person."
        )
    if tricks := _tricks_on(document.lines, found.line - 1):
        raise DocumentError(
            f"{where} {min(tricks)}, so it settles nothing. "
            "Tell the person what it says."
        )
    return found


def _tricks_on(lines: tuple[str, ...], place: int) -> set[str]:
    """Return what's wrong with a line, or with the sentence it's a part of."""
    before, line, after = lines[:place][-1:], lines[place], lines[place + 1 :][:1]
    return (
        _tricks([line])
        | (_tricks([*before, line]) - _tricks(before))
        | (_tricks([line, *after]) - _tricks(after))
    )


def _tricks(lines: Sequence[str]) -> set[str]:
    """Name the tricks in these lines, without the numbers of the lines.

    A soft hyphen is hidden too, and plenty of honest documents hold one.
    """
    return {
        warning.split(" ", 2)[2].removesuffix(".")
        for warning in find_warnings([*lines])
        if HIDDEN not in warning
    }


def _read_found(given: Any) -> Found:
    """Read one answer, with its words on one line each."""
    if not isinstance(given, dict) or given.keys() != {*Found._fields}:
        raise DocumentError(FIELDS)
    words = [given[field] for field in ("topic", "text", "said")]
    if not _is_whole(given["line"]) or not all(
        isinstance(each, str) and each.strip() for each in words
    ):
        raise DocumentError(FIELDS)
    topic, text, said = (" ".join(each.split()) for each in words)
    if len(text) > LONGEST_TEXT:
        raise DocumentError(
            f"{topic}: keep the text under {LONGEST_TEXT} characters. It's your short "
            "version, and only the words in said are proven."
        )
    return Found(topic, text, given["line"], said)


def _is_whole(line: object) -> bool:
    """Say whether this is a whole number. In Python, True counts as 1."""
    return isinstance(line, int) and not isinstance(line, bool)
