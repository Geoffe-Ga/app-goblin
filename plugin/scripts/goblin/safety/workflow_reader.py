"""Read a workflow file with its line numbers, using only Python itself.

This knows the part of YAML that workflows are written in. Anything else is
refused and never guessed at, because a wrong guess could hide a problem.
"""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass

TAB = "a tab where spaces belong"
ODD_LINE = "a line that fits nowhere"
TWICE = "the same name twice"
NOT_KNOWN = "an anchor, a tag or another rare mark"
NOT_CLOSED = "a quote or a bracket that never closes"
ODD_QUOTE = "a quoted text that can't be read"

# In a folded text, a line break reads as a space. This is a kind of space that no
# YAML file may hold, so each line can still be counted.
FOLD = "\v"

DOUBLE = r'"(?:[^"\\]|\\.)*"'
SINGLE = r"'(?:[^']|'')*'"
KEY = re.compile(
    rf"({DOUBLE}|{SINGLE}|[^\s\"'#\[\]{{}},&*!|>%@`?][^#]*?)\s*:(?:\s+(.*))?$"
)
QUOTED = re.compile(rf"({DOUBLE}|{SINGLE})\s*(?:#.*)?$", re.DOTALL)
COMMENT = re.compile(r"(?:^|\s)#.*$")
QUOTE_OR_COMMENT = re.compile(rf"({DOUBLE}|{SINGLE})|(?:^|\s)#.*$")
FLOW_PLAIN = re.compile(r"[^\s,\[\]{}:\"'#&*!|>%@`][^,\[\]{}:\"'#]*")
FLOW_QUOTED = re.compile(rf"{DOUBLE}|{SINGLE}")


class UnreadableError(Exception):
    """This file isn't written in the part of YAML that's known here."""

    def __init__(self, reason: str, line: int) -> None:
        """Keep the reason and the line."""
        self.reason = reason
        self.line = line
        super().__init__(f"line {line} has {reason}")


@dataclass(frozen=True)
class Scalar:
    """One value, and the line where its text starts."""

    text: str
    line: int

    def line_at(self, place: int) -> int:
        """Return the line that holds one character of the text."""
        before = self.text[:place]
        return self.line + before.count("\n") + before.count(FOLD)


@dataclass(frozen=True)
class Mapping:
    """Values by name."""

    items: dict[str, "Node"]
    line: int


@dataclass(frozen=True)
class Sequence:
    """Values in order."""

    items: list["Node"]
    line: int


Node = Scalar | Mapping | Sequence


def unquote(text: str, line: int) -> str:
    """Return what a quoted text says."""
    if text.startswith("'"):
        return text[1:-1].replace("''", "'")
    try:
        said: str = json.loads(text)
    except ValueError as error:
        raise UnreadableError(ODD_QUOTE, line) from error
    return said


def drop_comment(text: str) -> str:
    """Take a remark away, but not a # inside quotes."""
    return QUOTE_OR_COMMENT.sub(lambda match: match[1] or "", text)


def still_open(text: str) -> bool:
    """Say whether a bracket outside quotes still has to close."""
    bare = FLOW_QUOTED.sub("", text)
    return sum(map(bare.count, "[{")) > sum(map(bare.count, "]}"))


def indent_of(text: str) -> int:
    """Count the spaces a line starts with."""
    return len(text) - len(text.lstrip(" "))


class Flow:
    """Reads values written in brackets, like [main, dev]."""

    def __init__(self, text: str, line: int) -> None:
        """Start at the first bracket."""
        self.text = text
        self.line = line
        self.place = 0

    def fail(self) -> UnreadableError:
        """Build the error for a bracket that makes no sense."""
        return UnreadableError(NOT_CLOSED, self.line)

    def next_mark(self) -> str:
        """Skip spaces, and return the character that follows."""
        while self.text[self.place : self.place + 1].isspace():
            self.place += 1
        return self.text[self.place : self.place + 1]

    def take(self, mark: str) -> bool:
        """Step over a character when it comes next."""
        if self.next_mark() != mark:
            return False
        self.place += 1
        return True

    def word(self) -> Scalar:
        """Read one plain or quoted value."""
        quoted = self.next_mark() in {'"', "'"}
        match = (FLOW_QUOTED if quoted else FLOW_PLAIN).match(self.text, self.place)
        if match is None:
            raise self.fail()
        self.place = match.end()
        said = unquote(match[0], self.line) if quoted else match[0].strip()
        return Scalar(said, self.line)

    def value(self) -> Node:
        """Read whatever comes next."""
        if self.take("["):
            return Sequence(list(self.parts("]")), self.line)
        if self.take("{"):
            return Mapping(dict(self.pairs()), self.line)
        return self.word()

    def parts(self, end: str) -> Iterator[Node]:
        """Read values up to the closing bracket."""
        while not self.take(end):
            yield self.value()
            if not self.take(",") and self.next_mark() != end:
                raise self.fail()

    def pairs(self) -> Iterator[tuple[str, Node]]:
        """Read names and values up to the closing bracket."""
        while not self.take("}"):
            name = self.word().text
            if not self.take(":"):
                raise self.fail()
            yield name, self.value()
            if not self.take(",") and self.next_mark() != "}":
                raise self.fail()

    def whole(self) -> Node:
        """Read one value, and refuse anything after it but a remark."""
        value = self.value()
        if self.next_mark() not in {"", "#"}:
            raise self.fail()
        return value


class Reader:
    """Reads a file from top to bottom, one block at a time."""

    def __init__(self, text: str) -> None:
        """Split the text into lines."""
        self.lines = [line.rstrip("\r") for line in text.split("\n")]
        self.at = 0

    def fail(self, reason: str) -> UnreadableError:
        """Build an error for the line being read."""
        return UnreadableError(reason, self.at + 1)

    def next_indent(self) -> int:
        """Skip blank lines and remarks, and return the next indent, or -1."""
        while self.at < len(self.lines):
            line = self.lines[self.at]
            if "\t" in line[: len(line) - len(line.lstrip())]:
                raise self.fail(TAB)
            if line.strip() and not line.lstrip().startswith("#"):
                return indent_of(line)
            self.at += 1
        return -1

    def starts_item(self) -> bool:
        """Say whether the next line begins with a dash."""
        return re.match(r" *-(?:\s|$)", self.lines[self.at]) is not None

    def block(self, indent: int) -> Node:
        """Read everything that stands at one indent."""
        return self.sequence(indent) if self.starts_item() else self.mapping(indent)

    def mapping(self, indent: int) -> Mapping:
        """Read names and values."""
        items: dict[str, Node] = {}
        line = self.at + 1
        while self.next_indent() == indent and not self.starts_item():
            match = KEY.match(self.lines[self.at].strip())
            if match is None:
                raise self.fail(ODD_LINE)
            name = match[1]
            if name[0] in "\"'":
                name = unquote(name, self.at + 1)
            if name in items:
                raise self.fail(TWICE)
            items[name] = self.value(match[2] or "", indent)
        if self.next_indent() > indent:
            raise self.fail(ODD_LINE)
        return Mapping(items, line)

    def sequence(self, indent: int) -> Sequence:
        """Read values that each start with a dash."""
        items: list[Node] = []
        line = self.at + 1
        while self.next_indent() == indent and self.starts_item():
            rest = self.lines[self.at][indent + 1 :]
            if re.match(r"\s*-(?:\s|$)", rest):
                raise self.fail(NOT_KNOWN)
            if KEY.match(rest.strip()):
                # The dash counts as a space, so the rest is a block of its own.
                self.lines[self.at] = " " * (indent + 1) + rest
                items.append(self.block(indent_of(self.lines[self.at])))
            else:
                items.append(self.value(rest.strip(), indent))
        if self.next_indent() > indent:
            raise self.fail(ODD_LINE)
        return Sequence(items, line)

    def value(self, rest: str, indent: int) -> Node:
        """Read a value that starts on this line or below it."""
        if rest[:1] in {"&", "*", "!", "@", "`", "%"}:
            raise self.fail(NOT_KNOWN)
        if rest[:1] in {"|", ">"}:
            return self.long_text(indent, folded=rest[0] == ">")
        if rest[:1] in {"[", "{"}:
            return self.brackets(rest)
        if rest[:1] in {'"', "'"}:
            return self.quoted(rest)
        rest = COMMENT.sub("", rest)
        line = self.at + 1
        self.at += 1
        if rest:
            return Scalar(" ".join([rest, *self.more(indent)]), line)
        below = self.next_indent()
        if below > indent or (below == indent and self.starts_item()):
            return self.block(below)
        return Scalar("", line)

    def more(self, indent: int) -> Iterator[str]:
        """Return the lines that carry a plain value on."""
        while self.next_indent() > indent:
            yield COMMENT.sub("", self.lines[self.at].strip())
            self.at += 1

    def long_text(self, indent: int, *, folded: bool) -> Scalar:
        """Read a text that keeps going while it's indented."""
        self.at += 1
        start = self.at
        while self.at < len(self.lines) and (
            not self.lines[self.at].strip() or indent_of(self.lines[self.at]) > indent
        ):
            self.at += 1
        taken = self.lines[start : self.at]
        text = (FOLD if folded else "\n").join(line.strip() for line in taken)
        return Scalar(text.rstrip(), start + 1)

    def gather(self, rest: str, ends: re.Pattern[str]) -> tuple[str, int]:
        """Join lines until the text is complete, and return it with its line."""
        line = self.at + 1
        self.at += 1
        while not ends.search(rest) and self.at < len(self.lines):
            rest += " " + self.lines[self.at].strip()
            self.at += 1
        return rest, line

    def quoted(self, rest: str) -> Scalar:
        """Read a quoted value."""
        text, line = self.gather(rest, QUOTED)
        match = QUOTED.match(text)
        if match is None:
            raise UnreadableError(NOT_CLOSED, line)
        return Scalar(unquote(match[1], line), line)

    def brackets(self, rest: str) -> Node:
        """Read a value in brackets, which can run over several lines."""
        line = self.at + 1
        text = drop_comment(rest)
        self.at += 1
        while still_open(text):
            if self.at >= len(self.lines):
                raise UnreadableError(NOT_CLOSED, line)
            text += " " + drop_comment(self.lines[self.at].strip())
            self.at += 1
        return Flow(text, line).whole()


def read_workflow(text: str) -> Node:
    """Read a whole file.

    Raises:
        UnreadableError: The file uses something that isn't known here.
    """
    reader = Reader(text.removeprefix("\ufeff"))
    if reader.next_indent() == 0 and reader.lines[reader.at].rstrip() == "---":
        reader.at += 1
    indent = reader.next_indent()
    if indent < 0:
        return Mapping({}, 1)
    node = reader.block(indent)
    if reader.next_indent() >= 0:
        raise reader.fail(ODD_LINE)
    return node
