"""Find the functions of code that's written with braces, and how tangled each is.

Python's own library reads only Python. For JavaScript, Go and the like, this goes by
the braces and the words before them, so its numbers are close and not exact.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

# What people write inside these isn't code. A slash starts a pattern only where a
# value can stand, and divides anywhere else.
QUIET = re.compile(
    r"//[^\n]*|/\*.*?(?:\*/|\Z)"
    r"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`"
    r"|(?<=[(,=:\[!&|?{;])[ \t]*/(?![/*])"
    r"(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/",
    re.DOTALL,
)
NOT_A_BREAK = re.compile(r"[^\n]")
MARKS = re.compile(r"[(){};]")

# Each of these adds one way through a function.
ALWAYS = r"&&|\|\||\?\?|(?<=\s)\?(?=\s)|^[ \t]*case\s"
IN_WORDS = re.compile(rf"{ALWAYS}|(?<![\w.$])(?:if|for|while|guard)\b", re.MULTILINE)
WITH_PARENS = re.compile(
    rf"{ALWAYS}|(?<![\w.$])(?:if|elseif|for|foreach|while|catch)\s*\(", re.MULTILINE
)
# These write "if" with no parentheses after it. In the others it may be a word on a
# page, like "free if you ask".
NO_PARENS = frozenset({".go", ".rs", ".swift"})
ENDINGS = NO_PARENS | {
    ".c",
    ".cjs",
    ".cpp",
    ".cs",
    ".dart",
    ".java",
    ".js",
    ".jsx",
    ".kt",
    ".mjs",
    ".php",
    ".svelte",
    ".ts",
    ".tsx",
    ".vue",
}

NAMED = re.compile(r"\b(?:function|func|fn|fun)\b\s*\*?\s*(?:\([^()]*\)\s*)?([\w$]+)?")
GIVEN_A_NAME = re.compile(
    r"\s*(?:(?:export|default|const|let|var|public|private|protected|static|readonly)"
    r"\s+)*([\w$]+)\s*(?::[^=]*)?[:=](?!=)"
)
# What can stand between the parentheses and the brace: the kind of answer.
METHOD = re.compile(
    r"([\w$]+)\s*(?:<[^<>()]*>)?\s*\(\)\s*"
    r"(?::\s*[\w$][^()=?]*|throws\s[\w.,\s]+|async|const|override)?\s*"
)
NO_FUNCTION = re.compile(
    r"\W*(?:else\s+)?(?:if|elseif|for|foreach|while|switch|match|catch|with|using|lock"
    r"|synchronized|guard|when|select|class|struct|enum|interface|object|impl|trait"
    r"|extension|namespace|new)\b"
)
# The start of a function is looked for in this much text before its brace.
LONGEST_HEAD = 2000
OPENS, CLOSES = "([{", ")]}"


@dataclass
class Block:
    """What stands between two braces."""

    name: str | None
    is_function: bool
    # Where its statement begins, its brace, and the brace that closes it.
    head: int
    start: int
    end: int
    parens: int
    ways: int = field(default=1)


def find_blocks(text: str, ending: str) -> tuple[list[Block], int]:
    """Return each function, and how many ways lead through the code outside them.

    Args:
        text: The code.
        ending: What the file's name ends in, like ".ts".
    """
    quiet = QUIET.sub(lambda match: NOT_A_BREAK.sub(" ", match[0]), text)
    functions = [block for block in _pair_up(quiet) if block.is_function]
    outside = 1
    branches = IN_WORDS if ending in NO_PARENS else WITH_PARENS
    for branch in branches.finditer(quiet):
        around = [each for each in functions if each.start < branch.start() < each.end]
        if around:
            max(around, key=lambda block: block.start).ways += 1
        else:
            outside += 1
    return functions, outside


def _pair_up(quiet: str) -> Iterator[Block]:
    """Yield what's between each pair of braces, the inner ones first."""
    inside: list[Block] = []
    head = parens = 0
    for mark in MARKS.finditer(quiet):
        place = mark.start()
        if mark[0] == "{":
            block = _open(quiet, head, place, parens)
            inside.append(block)
            head, parens = place + 1, 0
        elif mark[0] == "}":
            if inside:
                block = inside.pop()
                block.end, parens = place, block.parens
                # What's in { a, b } belongs to the statement around it.
                head = block.head if parens else place + 1
                yield block
        elif mark[0] == ";":
            head = head if parens else place + 1
        else:
            parens = max(0, parens + (1 if mark[0] == "(" else -1))
    # A brace that nobody closed goes on to the end.
    for block in reversed(inside):
        block.end = len(quiet)
        yield block


def _open(quiet: str, head: int, place: int, parens: int) -> Block:
    """Say what a brace opens."""
    before = _last_line(quiet[max(head, place - LONGEST_HEAD) : place])
    is_function, name = _read_head(before)
    return Block(name, is_function, head, place, place, parens)


def _last_line(before: str) -> str:
    """Return the line that ends here, with the lines that its brackets reach over."""
    depth = 0
    for place in range(len(before) - 1, -1, -1):
        mark = before[place]
        if mark in CLOSES:
            depth += 1
        elif mark in OPENS:
            depth = max(0, depth - 1)
        elif mark == "\n" and not depth and before[place:].strip():
            return before[place + 1 :]
    return before


def _read_head(before: str) -> tuple[bool, str | None]:
    """Say whether these words begin a function, and what it's called."""
    if before.rstrip().endswith("=>"):
        given = GIVEN_A_NAME.match(before)
        return True, given[1] if given else None
    if NO_FUNCTION.match(before):
        return False, None
    if named := NAMED.search(before):
        return True, named[1]
    method = METHOD.search(_empty_parens(before))
    is_method = method is not None and method.end() == len(_empty_parens(before))
    return is_method, method[1] if method and is_method else None


def _empty_parens(text: str) -> str:
    """Take out what's in parentheses, however deep it goes."""
    depth, kept = 0, []
    for mark in text:
        if mark == ")":
            depth = max(0, depth - 1)
        if not depth:
            kept.append(mark)
        if mark == "(":
            depth += 1
    return "".join(kept)
