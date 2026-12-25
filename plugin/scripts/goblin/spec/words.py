"""Read the parts of a spec's data, and say what's wrong with one."""

from collections.abc import Iterator
from typing import Any


def one_line(words: str) -> str:
    """Put words on one line, so they can't start a heading or a new part."""
    return " ".join(words.split())


def check_lines(lines: Any, part: str, spot: str) -> Iterator[str]:
    """Say whether a part is anything but a list of words."""
    if not isinstance(lines, list) or not all(map(has_words, lines)):
        yield f'{spot} needs "{part}" to be a list of sentences.'


def check_parts(
    held: Any,
    where: str,
    *,
    words: tuple[str, ...] = (),
    may: tuple[str, ...] = (),
    others: tuple[str, ...] = (),
) -> Iterator[str]:
    """Say which parts hold no words, and which ones nothing would read."""
    if not isinstance(held, dict):
        yield f"{where} has to be an object with named parts."
        return
    for part in (*words, *(each for each in may if each in held)):
        if not has_words(held.get(part)):
            yield f'{where} needs words in "{part}".'
    for part in sorted(held.keys() - {*words, *may, *others}):
        yield f'{where} has a part called "{part}", and nothing reads that.'


def has_words(held: object) -> bool:
    """Say whether this is text with something in it."""
    return isinstance(held, str) and bool(held.strip())


def part_of(held: Any, part: str, otherwise: object = None) -> Any:
    """Return one part, also when there's nothing to take it from."""
    return held.get(part, otherwise) if isinstance(held, dict) else otherwise
