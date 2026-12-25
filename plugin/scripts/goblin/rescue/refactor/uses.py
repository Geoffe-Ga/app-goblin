"""Find out how many files depend on each file, and so break when it does."""

import posixpath
import re
from collections.abc import Iterable, Iterator, Mapping
from pathlib import PurePosixPath

PYTHON = ".py"
SCRIPTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte")
# The languages whose files name each other in a way that can be followed here.
FOLLOWED = frozenset({PYTHON, *SCRIPTS})

FROM = re.compile(
    r"^[ \t]*from[ \t]+([.\w]+)[ \t]+import[ \t]+(\([^)]*\)|[^\n#;]+)", re.MULTILINE
)
IMPORT = re.compile(r"^[ \t]*import[ \t]+([^\n#;]+)", re.MULTILINE)
WORD = re.compile(r"[\w.]+")
NAMED_FILE = re.compile(
    r"(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*)[\"']([^\"'\n]+)[\"']"
)
# A short name for the folder that holds the app's code.
SHORT = re.compile(r"(?:@|~|\$lib)/")


def count_dependents(texts: Mapping[str, str]) -> dict[str, int]:
    """Return how many files use each file, directly or through another one."""
    code = {path: text for path, text in texts.items() if _ending(path) in FOLLOWED}
    used_by: dict[str, set[str]] = {path: set() for path in code}
    for path, text in code.items():
        read = _read_python if _ending(path) == PYTHON else _read_scripts
        for used in read(path, text, code.keys()):
            used_by[used].add(path)
    return {path: len(_reach(path, used_by)) for path in code}


def _reach(path: str, used_by: Mapping[str, set[str]]) -> set[str]:
    """Return every file that breaks with this one."""
    found: set[str] = set()
    waiting = [path]
    while waiting:
        new = used_by[waiting.pop()] - found
        found |= new
        waiting += new
    # Two files can use each other, and neither depends on itself.
    return found - {path}


def _read_python(path: str, text: str, files: Iterable[str]) -> Iterator[str]:
    """Yield each of the app's files that a Python file imports."""
    folder = PurePosixPath(path).parent
    for module, names in FROM.findall(text):
        dots = len(module) - len(module.lstrip("."))
        base = module.strip(".").replace(".", "/")
        inside = [f"{base}/{name}".strip("/") for name in WORD.findall(names)]
        if dots:
            start = folder.joinpath(*[".."] * (dots - 1)).as_posix()
            homes = [posixpath.normpath(start)]
        else:
            homes = [folder.as_posix(), "."]
        for name in (*inside, base):
            yield from _find(homes, name, (".py", "/__init__.py"), files)
    for names in IMPORT.findall(text):
        for part in names.split(","):
            module = WORD.match(part.strip())
            if module:
                name = module[0].replace(".", "/")
                homes = [folder.as_posix(), "."]
                yield from _find(homes, name, (".py", "/__init__.py"), files)


def _read_scripts(path: str, text: str, files: Iterable[str]) -> Iterator[str]:
    """Yield each of the app's files that a JavaScript or TypeScript file imports."""
    folder = PurePosixPath(path).parent.as_posix()
    endings = ("", *SCRIPTS, *(f"/index{ending}" for ending in SCRIPTS))
    for name in NAMED_FILE.findall(text):
        if name.startswith("."):
            homes = [folder]
        elif SHORT.match(name):
            homes, name = ["src", "src/lib", "app", "."], SHORT.sub("", name, count=1)
        else:
            continue
        # TypeScript names a .ts file by the .js that's made from it.
        written = [name, re.sub(r"\.[cm]?jsx?$", "", name)]
        for each in dict.fromkeys(written):
            yield from _find(homes, each, endings, files)


def _find(
    homes: Iterable[str], name: str, endings: Iterable[str], files: Iterable[str]
) -> Iterator[str]:
    """Yield the first file with this name, in the order of the homes."""
    for home in homes:
        for ending in endings:
            path = posixpath.normpath(f"{home}/{name}{ending}")
            if path in files:
                yield path
                return


def _ending(path: str) -> str:
    """Return what a file's name ends in."""
    return PurePosixPath(path).suffix.lower()
