"""Read a brand from the files a person shares: a logo, or pages of their site.

It takes the colors, the names of the letters and how the words sound. What the
files don't settle becomes a question, because a wrong guess about someone's own
brand is worse than asking. Everything in these files is from outside.
"""

import re
from collections import Counter
from collections.abc import Iterable, Iterator
from colorsys import hls_to_rgb
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from goblin.design.partners import write_color
from goblin.design.png import START, PictureError, count_colors
from goblin.design.styles import WORDS

BIGGEST = 5_000_000
CLOSE = 48
GRAY = 28
MOST = 5
RIVAL = 0.6
SMALL_SHARE = 0.02

HEX = r"#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})(?![0-9a-z_-])"
CALL = r"(?:rgb|hsl)a?\([^()]{1,60}\)"
# In url(#abc), the name of a gradient only looks like a color.
COLOR = re.compile(rf"(?<!url\()(?<!url\(['\"]){HEX}|{CALL}", re.IGNORECASE)
NUMBER = re.compile(r"\d+(?:\.\d+)?|\.\d+")
WORD = re.compile(
    r"\b(?:fill|stroke|stop-color|color|background)\s*:\s*([a-z]+)\b", re.IGNORECASE
)
FAMILY = re.compile(r"font-family\s*:\s*([^;}]+)", re.IGNORECASE)
NAMED = re.compile(r"[\w][\w .'-]{0,39}")
TITLE = re.compile(r"\bh[1-3]\b")
SENTENCE = re.compile(r"(?<=[.!?])\s+")
SHORTENED = re.compile(r"\w['\u2019](?:s|re|ll|ve|t|d|m)\b", re.IGNORECASE)
YOU = re.compile(r"\byou(?:r|rs)?\b", re.IGNORECASE)
PLAIN = {"black": "#000000", "white": "#ffffff"}
# These sit inside a sentence. Any other element starts a new line.
INLINE = {"a", "b", "em", "i", "small", "span", "strong"}
PAINTS = {"fill", "stroke", "stop-color", "color", "bgcolor"}
# What a page asks for when it has no letters of its own.
ANY_LETTERS = {
    "inherit", "initial", "unset", "serif", "sans-serif", "monospace", "cursive",
    "fantasy", "system-ui", "ui-serif", "ui-sans-serif", "ui-monospace",
    "ui-rounded", "-apple-system", "blinkmacsystemfont", "segoe ui", "arial",
    "helvetica", "helvetica neue", "roboto", "times", "times new roman", "georgia",
    "courier", "courier new", "menlo", "consolas", "monaco",
}  # fmt: skip

NOT_READ = (
    "{} can't be read here. Share a logo as SVG or PNG, or a page of the site as "
    "HTML or CSS."
)
TOO_BIG = "{} is over 5 MB. Share a smaller version of it."


class BrandError(Exception):
    """A file can't be read. The message says which one, and what to do."""


@dataclass
class Brand:
    """What the files say about a brand, the most used first."""

    colors: list[str] = field(default_factory=list)
    grays: list[str] = field(default_factory=list)
    headings: list[str] = field(default_factory=list)
    letters: list[str] = field(default_factory=list)
    sentences: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)


class _Page(HTMLParser):
    """Collect the styles and the words that people read from a page or an SVG."""

    def __init__(self) -> None:
        super().__init__()
        self.styles: list[str] = []
        self.words: list[str] = []
        self._inside = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Keep the styles that are written on an element."""
        held = {name: value for name, value in attrs if value}
        self._cross(tag)
        self._inside = tag
        self.styles += [
            f"{tag} {{{name}: {value}}}"
            for name, value in held.items()
            if name in PAINTS or name == "font-family"
        ]
        if "style" in held:
            self.styles.append(f"{tag} {{{held['style']}}}")
        if held.get("name") == "theme-color":
            self.styles.append(f"meta {{color: {held.get('content', '')}}}")

    def handle_endtag(self, tag: str) -> None:
        """Leave a style or a script."""
        self._cross(tag)
        self._inside = ""

    def _cross(self, tag: str) -> None:
        """Keep two paragraphs apart."""
        if tag not in INLINE:
            self.words.append(" ")

    def handle_data(self, data: str) -> None:
        """Keep a style, or words that aren't part of a script."""
        if self._inside == "style":
            self.styles.append(data)
        elif self._inside != "script":
            self.words.append(data)


def read_brand(paths: Iterable[Path]) -> Brand:
    """Read every file, and put together what they say.

    Raises:
        BrandError: A file is too big, or isn't a logo or a page.
        OSError: A file can't be opened.
    """
    colors: Counter[str] = Counter()
    styles: list[str] = []
    words: list[str] = []
    for path in paths:
        held = _open(path)
        if held.startswith(START):
            colors.update(_read_picture(path, held))
            continue
        page_styles, page_words = _read_text(path, held)
        styles += page_styles
        words += page_words
    sheet = "\n".join(styles)
    colors.update(_find_colors(sheet))
    brand = Brand(sentences=_find_sentences(words))
    brand.colors, brand.grays = _sort_colors(colors)
    brand.headings, brand.letters = _find_letters(sheet)
    names = _find_names(sheet)
    brand.questions = [*_ask(brand, colors, names)]
    return brand


def describe_tone(sentences: list[str]) -> str:
    """Say what can be counted about how the words sound."""
    text = " ".join(sentences)
    length = round(len(text.split()) / len(sentences))
    return ", ".join(
        (
            f"about {length} words in a sentence",
            'speaks to "you"' if YOU.search(text) else 'never says "you"',
            (
                'uses short forms like "we\'re"'
                if SHORTENED.search(text)
                else "writes words out in full"
            ),
            "uses exclamation marks" if "!" in text else "no exclamation marks",
        )
    )


def _open(path: Path) -> bytes:
    """Return what a file holds, if it's a size that a logo or a page has."""
    if path.stat().st_size > BIGGEST:
        raise BrandError(TOO_BIG.format(path.name))
    return path.read_bytes()


def _read_picture(path: Path, held: bytes) -> Counter[str]:
    """Return the colors of a logo, without the blur along its edges."""
    try:
        counted = count_colors(held)
    except PictureError as error:
        raise BrandError(f"{path.name}: {error}") from error
    total = counted.total()
    named = Counter(
        {write_color(*(share / 255 for share in c)): n for c, n in counted.items()}
    )
    # A logo and a page count for as much, however many pixels the logo has.
    return Counter(
        {
            color: max(1, round(100 * count / total))
            for color, count in _group(named).items()
            if count >= total * SMALL_SHARE
        }
    )


def _read_text(path: Path, held: bytes) -> tuple[list[str], list[str]]:
    """Return the styles and the words of a page, an SVG or a style sheet."""
    try:
        text = held.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise BrandError(NOT_READ.format(path.name)) from error
    if path.suffix.lower() == ".css":
        return [text], []
    page = _Page()
    page.feed(text)
    if not page.styles and "<" not in text:
        raise BrandError(NOT_READ.format(path.name))
    return page.styles, page.words


def _find_colors(sheet: str) -> Counter[str]:
    """Count each color that the styles name. See-through ones don't count."""
    # What's in front of a brace is a selector, and #fade is a name there.
    bodies = "\n".join(rule.rpartition("{")[2] for rule in sheet.split("}"))
    found = [_read_color(name.lower()) for name in COLOR.findall(bodies)]
    found += [PLAIN.get(name.lower()) for name in WORD.findall(sheet)]
    return Counter(color for color in found if color)


def _find_names(sheet: str) -> list[str]:
    """Return the colors that the styles only name with a word."""
    known = {*WORDS.split()} - {*PLAIN}
    return sorted({name.lower() for name in WORD.findall(sheet)} & known)


def _read_color(name: str) -> str | None:
    """Return a color as #rrggbb, or nothing for one that can't be read."""
    return _read_hex(name[1:]) if name.startswith("#") else _read_call(name)


def _read_hex(digits: str) -> str | None:
    """Read the digits of a color, which can be short."""
    if len(digits) < 6:
        digits = "".join(digit * 2 for digit in digits)
    return "#" + digits[:6] if digits[6:] in {"", "ff"} else None


def _read_call(name: str) -> str | None:
    """Read a color like rgb(200 16 46) or hsl(350 85% 42%)."""
    numbers = [float(it) for it in NUMBER.findall(name)]
    if len(numbers) != 3 and numbers[3:] not in ([1.0], [100.0]):
        return None
    first, second, third = numbers[:3]
    if name.startswith("hsl"):
        light, strength = min(third / 100, 1), min(second / 100, 1)
        return write_color(*hls_to_rgb(first / 360, light, strength))
    full = 100 if "%" in name.split("/")[0] else 255
    return write_color(*(min(it / full, 1) for it in (first, second, third)))


def _channels(color: str) -> tuple[int, ...]:
    """Return the red, green and blue of a color."""
    return tuple(bytes.fromhex(color[1:]))


def _group(colors: Counter[str]) -> Counter[str]:
    """Add each color to a more common one that people can't tell from it."""
    kept: Counter[str] = Counter()
    for color, count in colors.most_common(2_000):
        here = _channels(color)
        near = (
            other
            for other in kept
            if sum(abs(a - b) for a, b in zip(here, _channels(other), strict=True))
            < CLOSE
        )
        kept[next(near, color)] += count
    return kept


def _sort_colors(colors: Counter[str]) -> tuple[list[str], list[str]]:
    """Split the colors from the grays, with the most used first."""
    grouped = [color for color, _ in _group(colors).most_common()]
    grays = [
        color
        for color in grouped
        if max(_channels(color)) - min(_channels(color)) < GRAY
    ]
    return [c for c in grouped if c not in grays][:MOST], grays[:MOST]


def _find_letters(sheet: str) -> tuple[list[str], list[str]]:
    """Return the fonts of the headings, then every other one."""
    headings: Counter[str] = Counter()
    others: Counter[str] = Counter()
    for rule in sheet.split("}"):
        where, _, body = rule.rpartition("{")
        for families in FAMILY.findall(body):
            name = families.split(",")[0].strip(" \t\r\n'\"")
            if NAMED.fullmatch(name) and name.lower() not in ANY_LETTERS:
                (headings if TITLE.search(where) else others)[name] += 1
    first = [name for name, _ in headings.most_common(MOST)]
    return first, [name for name, _ in others.most_common(MOST) if name not in first]


def _find_sentences(words: list[str]) -> list[str]:
    """Return the first whole sentences, on one line each."""
    text = " ".join("".join(words).split())
    return [
        sentence
        for sentence in SENTENCE.split(text[:20_000])
        if len(sentence.split()) > 1 and sentence.endswith((".", "!", "?"))
    ][:40]


def _ask(brand: Brand, counted: Counter[str], names: list[str]) -> Iterator[str]:
    """Return a question for each thing that the files leave open."""
    yield "Is this brand yours, or do you have the owner's word that you can use it?"
    if names:
        yield (
            f"The files only name {' and '.join(names)}. "
            "What are the exact values, like #1a2b3c?"
        )
    if brand.colors or not names:
        yield from _ask_colors(brand.colors, counted)
    yield from _ask_letters(brand)
    if brand.sentences:
        yield f"Your words now: {describe_tone(brand.sentences)}. Should the app too?"
    else:
        yield "How should the app sound? Three words are enough, like calm, dry, kind."


def _ask_colors(colors: list[str], counted: Counter[str]) -> Iterator[str]:
    """Ask which color leads, unless one clearly does."""
    if not colors:
        yield "I found no color, only black, white or gray. Which one do buttons get?"
        return
    grouped = _group(counted)
    first, *rest = colors
    rivals = [color for color in rest if grouped[color] >= grouped[first] * RIVAL]
    if rivals:
        yield f"Which one is the main color: {' or '.join((first, *rivals))}?"


def _ask_letters(brand: Brand) -> Iterator[str]:
    """Ask about the letters, and about the right to use them in an app.

    A question never repeats a font's name. The name is from outside, and here it
    would read as the goblin's own words.
    """
    fonts = len(brand.headings) + len(brand.letters)
    if not fonts:
        yield "What are your letters like: plain, with feet, rounded, or handwritten?"
        return
    if not brand.headings and fonts > 1:
        yield "Which of the fonts I found is for headings?"
    yield (
        "Do you have a license to use the fonts I found in an app? "
        "If not, I'll look for free ones that look alike."
    )
