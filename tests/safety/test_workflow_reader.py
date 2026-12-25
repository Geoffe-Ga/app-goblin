"""The small reader agrees with a full one, or says that it can't read a file."""

from pathlib import Path
from typing import Any

import pytest
import yaml
from goblin.safety.workflow_reader import (
    Mapping,
    Node,
    Scalar,
    UnreadableError,
    read_workflow,
)

ROOT = Path(__file__).parent.parent.parent
REAL = [
    *sorted((ROOT / ".github" / "workflows").glob("*.yml")),
    *sorted((ROOT / "plugin" / "templates").rglob("*.yml.tmpl")),
    ROOT / ".pre-commit-config.yaml",
]

EVERY_SHAPE = """\
---
# A remark
name: "Say \\"hi\\"\\n"   # after a value
'on':
  push:
    branches: [main, 'it''s', "a # b"]   # in brackets
  workflow_dispatch:
empty: {}
none: []
map: {a: b, "c": [d, {e: f}], }
long: [
  one,   # first
  two,
]
url: https://example.com/#here
time: 12:30
folded: >-
  one
  two

literal: |
  # not a remark
  key: value

    deeper
plain text: goes on
  and on   # remark
quoted: "goes
  on"
steps:
- uses: a/b@c
  with:
    ref: ${{ github.sha }}

- run: echo
-
  name: below
- - nested
last:
"""


def plain(node: Node) -> Any:
    """Return a node the way a full reader would, with spaces evened out."""
    if isinstance(node, Scalar):
        return " ".join(node.text.split())
    if isinstance(node, Mapping):
        return {name: plain(value) for name, value in node.items.items()}
    return [plain(value) for value in node.items]


def even(value: Any) -> Any:
    """Even out the spaces in what a full reader returns."""
    if isinstance(value, dict):
        return {name: even(item) for name, item in value.items()}
    if isinstance(value, list):
        return [even(item) for item in value]
    return " ".join(value.split())


def full(text: str) -> Any:
    """Read a file with PyYAML, and keep every value as text."""
    return even(yaml.load(text, yaml.BaseLoader))  # nosec B506 - builds only text


@pytest.mark.parametrize("path", REAL, ids=lambda path: path.name)
def test_real_files_read_the_same(path: Path) -> None:
    """Each workflow here, and each one the goblin writes."""
    text = path.read_text(encoding="utf-8")

    assert plain(read_workflow(text)) == full(text)


def test_every_known_shape_reads_the_same() -> None:
    """The ways people write a value in a workflow."""
    text = EVERY_SHAPE.replace("- - nested\n", "")

    assert plain(read_workflow(text)) == full(text)


@pytest.mark.parametrize("text", ["", "\n# Only a remark\n", "\ufeff"])
def test_an_empty_file_holds_nothing(text: str) -> None:
    """There's nothing to check in it."""
    assert read_workflow(text) == Mapping({}, 1)


def test_windows_line_ends_change_nothing() -> None:
    """The same file, saved on another computer."""
    assert plain(read_workflow("a: b\r\nc:\r\n  - d\r\n")) == {"a": "b", "c": ["d"]}


def test_each_value_knows_its_line() -> None:
    """The person has to find the place."""
    tree = read_workflow("a: 1\n\nb:\n  - run: |\n      one\n      two\n  - {c: d}\n")

    lines = {}
    waiting = [tree]
    while waiting:
        node = waiting.pop()
        if isinstance(node, Scalar):
            lines[node.text] = node.line
        elif isinstance(node, Mapping):
            waiting.extend(node.items.values())
        else:
            waiting.extend(node.items)

    assert lines == {"1": 1, "one\ntwo": 5, "d": 7}


@pytest.mark.parametrize(
    "text, message",
    [
        ("a: &x b", "line 1 has an anchor, a tag or another rare mark"),
        ("a: 1\nb: *x", "line 2 has an anchor, a tag or another rare mark"),
        ("a: !!str b", "line 1 has an anchor, a tag or another rare mark"),
        ("a:\n  - - b", "line 2 has an anchor, a tag or another rare mark"),
        ("a:\n\tb: c", "line 2 has a tab where spaces belong"),
        ("a: b\na: c", "line 2 has the same name twice"),
        ("just words", "line 1 has a line that fits nowhere"),
        ("? a\n: b", "line 1 has a line that fits nowhere"),
        ("a:\n    b: c\n  d: e", "line 3 has a line that fits nowhere"),
        ("a:\n    - b\n  - c", "line 3 has a line that fits nowhere"),
        ("a:\n  - b: c\n    - d", "line 3 has a line that fits nowhere"),
        ("a: b\n- c", "line 2 has a line that fits nowhere"),
        ("a: [b\nc: d", "line 1 has a quote or a bracket that never closes"),
        ("a: [b] c", "line 1 has a quote or a bracket that never closes"),
        ("a: [b: [c]", "line 1 has a quote or a bracket that never closes"),
        ("a: [b c: d]", "line 1 has a quote or a bracket that never closes"),
        ("a: {b}", "line 1 has a quote or a bracket that never closes"),
        ("a: {b: c [}]", "line 1 has a quote or a bracket that never closes"),
        ("a: {b: c : d}", "line 1 has a quote or a bracket that never closes"),
        ("a: [&b]", "line 1 has a quote or a bracket that never closes"),
        ('a: "b\nc: d', "line 1 has a quote or a bracket that never closes"),
        ('a: "b" c', "line 1 has a quote or a bracket that never closes"),
        ('a: "\\x41"', "line 1 has a quoted text that can't be read"),
        ("---\na: b\n---\nc: d", "line 3 has a line that fits nowhere"),
    ],
)
def test_anything_else_is_refused(text: str, message: str) -> None:
    """A guess could hide a problem."""
    with pytest.raises(UnreadableError) as error:
        read_workflow(text)

    assert str(error.value) == message
