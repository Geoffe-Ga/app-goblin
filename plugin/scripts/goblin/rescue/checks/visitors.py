"""Work out which files of an app reach the people who visit it.

A key in one of these is out, whatever the repo's settings are. The walk starts
at the pages and follows what each file brings in, the way a build tool does.
"""

import re
from collections.abc import Iterator, Mapping
from posixpath import dirname, join, normpath

SCRIPT = re.compile(
    r"<script[^>]{0,500}?\bsrc=[\"']([^\"':]{1,300})[\"']", re.IGNORECASE
)
BROUGHT_IN = re.compile(
    r"(?:\bfrom|\bimport|\brequire\(|\bimport\()\s{0,5}[\"']((?:\.{1,2}|@|~)/[^\"']{1,300})"
)
USES_BROWSER = re.compile(r"\s*[\"']use client[\"']")
# Files that a web server hands out as they are.
HANDED_OUT = re.compile(r"(?:.*/)?(?:public|static)/.+")
FIRST_FILE = re.compile(
    r"(?:.*/)?(?:App\.(?:js|jsx|tsx|vue|svelte)|(?:index|main)\.(?:jsx|tsx))"
)
# What an import can leave out at the end of a file's name.
ENDINGS = (
    "",
    *(".ts", ".tsx", ".js", ".jsx", ".mjs", ".vue", ".svelte"),
    *("/index.ts", "/index.tsx", "/index.js", "/index.jsx"),
)


def find_visitor_files(texts: Mapping[str, str]) -> set[str]:
    """Return the files that a visitor's browser or phone downloads."""
    waiting = [path for path, text in texts.items() if _is_first(path, text)]
    reached: set[str] = set()
    while waiting:
        path = waiting.pop()
        if path not in reached:
            reached.add(path)
            waiting += _brought_in(path, texts)
    return reached


def _is_first(path: str, text: str) -> bool:
    """Say whether the app sends a file to visitors without another asking for it."""
    return (
        path.endswith((".html", ".htm"))
        or HANDED_OUT.fullmatch(path) is not None
        or FIRST_FILE.fullmatch(path) is not None
        or USES_BROWSER.match(text) is not None
    )


def _brought_in(path: str, texts: Mapping[str, str]) -> Iterator[str]:
    """Return the app's own files that one file brings in."""
    here = dirname(path)
    names = [
        normpath(join(here, name.lstrip("/"))) for name in SCRIPT.findall(texts[path])
    ]
    for name in BROUGHT_IN.findall(texts[path]):
        if name.startswith("."):
            names.append(normpath(join(here, name)))
        else:
            # A short form for the folder that holds the code.
            top, inside, _ = path.partition("src/")
            names += [join(top if inside else "", "src", name[2:]), name[2:]]
    for name in names:
        yield from (f"{name}{end}" for end in ENDINGS if f"{name}{end}" in texts)
