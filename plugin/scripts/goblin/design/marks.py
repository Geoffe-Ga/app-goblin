"""Check that a page says what each picture shows, or that it only decorates.

A screen reader reads out the name of a file when a picture has no words. So each
one needs words, or a mark that says it can be passed by: alt="" on a picture,
aria-hidden="true" on a drawing in the page. It reads HTML, and what JSX, Vue and
templates make of it.
"""

import re
from collections.abc import Iterator
from functools import reduce
from pathlib import Path

from goblin.design.drawings import HEADER
from goblin.design.page import PageError

# What's between braces can hold a ">", like an arrow function does, and braces of
# its own. Deeper than this, a page is hard to read for people too.
DEEPEST = 6
BRACES = reduce(
    lambda inner, _: rf"\{{(?:[^{{}}]|{inner})*\}}", range(DEEPEST - 1), r"\{[^{}]*\}"
)
QUOTED = r"\"[^\"]*\"|'[^']*'"
START = re.compile(r"<(?:img|image|svg)\b", re.IGNORECASE)
TAG = re.compile(
    rf"<(?P<name>img|image|svg)\b(?P<inside>(?:{QUOTED}|{BRACES}|[^\"'{{}}>])*)>",
    re.IGNORECASE,
)
ATTRIBUTE = re.compile(
    rf"(?<![\w:.-]):?(?P<name>[a-zA-Z][\w-]*)"
    rf"(?:\s*=\s*(?P<value>{QUOTED}|{BRACES}|[^\s\"'{{}}>]+))?"
)
IN_BRACES = re.compile(rf"\{{\s*({QUOTED})\s*\}}")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
TITLE = re.compile(r"<title\b[^>]*>\s*\S")
# These say that something is a picture, and not what it shows.
EMPTY_WORDS = re.compile(
    r"(?:image|picture|photo|icon|logo|graphic|img)|.*\.(?:svg|png|jpe?g|gif|webp|avif)",
    re.IGNORECASE,
)

PASSED_BY = {"presentation", "none"}

NEITHER = "{} is no page, and no picture that every browser shows. Save it as WebP."
UNREADABLE = "I can't read this tag to its end, so look at it yourself."
NO_ALT = (
    'This picture has no alt. Say what it shows, or write alt="" if it only decorates.'
)
NO_MARK = (
    'This drawing has no words. Give it role="img" and an aria-label, or '
    'aria-hidden="true" if it only decorates.'
)
NOT_WORDS = "{!r} doesn't say what the picture shows."
BOTH = "This is marked as decoration, and it has words too. Take one of the two out."
DECORATION = f'{HEADER} only decorates. Write alt="", so that nobody has to hear it.'


def check_marks(path: Path) -> Iterator[str]:
    """Name each picture on a page that a screen reader can't make sense of.

    Raises:
        PageError: The file isn't a page.
        OSError: The page can't be read.
    """
    text = path.read_bytes().decode(errors="replace")
    if "<" not in text or "\0" in text:
        raise PageError(NEITHER.format(path.name))
    # Every line has to keep its number.
    page = COMMENT.sub(lambda comment: "\n" * comment[0].count("\n"), text)
    for start in START.finditer(page):
        if problem := _check_tag(page, TAG.match(page, start.start())):
            line = page.count("\n", 0, start.start()) + 1
            yield f"{path.name}, line {line}: {problem}"


def _check_tag(page: str, tag: re.Match[str] | None) -> str:
    """Say what's wrong with one picture or drawing."""
    if not tag:
        return UNREADABLE
    held = _read_attributes(tag["inside"])
    if tag["name"].lower() == "svg":
        return _check_drawing(held, _inside(page, tag))
    return _check_picture(held)


def _read_attributes(inside: str) -> dict[str, str]:
    """Return what a tag sets, without the quotes around it."""
    return {
        found["name"].lower(): _unwrap(found["value"] or "")
        for found in ATTRIBUTE.finditer(inside)
    }


def _unwrap(value: str) -> str:
    """Take the quotes off a value, and the braces that JSX puts around them."""
    if held := IN_BRACES.fullmatch(value):
        value = held[1]
    return value.strip("\"'")


def _inside(page: str, tag: re.Match[str]) -> str:
    """Return what's between a drawing's first and last tag."""
    if tag["inside"].endswith("/"):
        return ""
    return page[tag.end() :].partition("</svg>")[0]


def _check_picture(held: dict[str, str]) -> str:
    """Say what's wrong with one <img>."""
    alt = held.get("alt", "").strip()
    more = held.get("aria-label") or held.get("title")
    if held.get("aria-hidden") == "true" or held.get("role") in PASSED_BY:
        return BOTH if alt or more else ""
    if "alt" not in held:
        return NO_ALT
    if alt:
        is_header = held.get("src", "").rpartition("/")[2] == HEADER
        return DECORATION if is_header else _check_words(alt)
    return BOTH if more else ""


def _check_words(words: str) -> str:
    """Refuse words that only say that it's a picture."""
    return NOT_WORDS.format(words) if EMPTY_WORDS.fullmatch(words) else ""


def _check_drawing(held: dict[str, str], inside: str) -> str:
    """Say what's wrong with one <svg>."""
    words = held.get("aria-label", "").strip()
    named = words or held.get("aria-labelledby") or TITLE.search(inside)
    if held.get("aria-hidden") == "true":
        return BOTH if words else ""
    if not named or held.get("role") != "img":
        return NO_MARK
    return _check_words(words)
