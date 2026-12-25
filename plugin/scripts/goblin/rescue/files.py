"""Read the files of a half-built app, and what its history says. Change nothing."""

import os
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from goblin.safety.quote import show_hidden
from goblin.safety.secrets import GitError, git, hide, read_lines

# Tools make these again by themselves, and nothing of the app's own is in them.
CACHES = frozenset(
    {
        ".git",
        ".gradle",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "__pycache__",
    }
)
# Code that other people wrote, or that a build puts together from the rest.
OTHERS = frozenset(
    {
        ".next",
        ".venv",
        "Pods",
        "bower_components",
        "build",
        "dist",
        "node_modules",
        "target",
        "vendor",
        "venv",
    }
)
SKIPPED = CACHES | OTHERS
BIGGEST = 1_000_000
LONGEST_PATH = 120
REMOTE = re.compile(r"^remote\.[^\n]*\.url\n(.+)$", re.MULTILINE)
SUBMODULE = re.compile(r"^\s*url\s*=\s*(\S+)", re.MULTILINE)
# A repo's address, or its short form like git@github.com:owner/name.git.
REPO = re.compile(
    r"(?:\w+://(?:[^/]*@)?([\w.-]+(?::\d+)?)/|(?:[\w.-]+@)?([\w.-]+):(?!//))"
    r"([\w.~/-]+?)(?:\.git)?/?"
)


@dataclass(frozen=True)
class Place:
    """Where something was found, for a person to look it up."""

    path: str
    where: str = ""

    def __str__(self) -> str:
        """Return the place, with nothing hidden in it and no key."""
        path = show_hidden(hide(self.path))
        short = path if len(path) <= LONGEST_PATH else f"{path[:LONGEST_PATH]}..."
        return f"{short}{self.where}"


@dataclass(frozen=True)
class Line:
    """One line of the app, now or in its history."""

    place: Place
    text: str = field(repr=False)


@dataclass
class App:
    """What could be read of an app, and what couldn't."""

    texts: dict[str, str] = field(default_factory=dict)
    names: list[str] = field(default_factory=list)
    # Pictures, fonts and database files: named, with no lines to read.
    textless: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)
    repos: list[str] = field(default_factory=list)
    history: list[Line] = field(default_factory=list)

    def lines(self) -> Iterator[Line]:
        """Return each line of each file, as it is now."""
        for path, text in self.texts.items():
            for number, line in enumerate(text.splitlines(), 1):
                yield Line(Place(path, f", line {number}"), line)


def read_app(folder: Path) -> App:
    """Read an app's folder and its history.

    Raises:
        OSError: The folder isn't there, or can't be read.
    """
    app = App()
    # Listing it first makes a wrong path fail, where walking it finds nothing.
    entries = {path.name for path in folder.iterdir()}
    for path in _files_in(folder, app):
        name = path.relative_to(folder).as_posix()
        try:
            _read_file(path, name, app)
        except OSError:
            app.unread.append(f"{Place(name)}, which can't be read")
    if app.textless:
        first, more = Place(app.textless[0]), len(app.textless) - 1
        others = f" and {more} more like it" if more else ""
        app.unread.append(f"{first}{others}, with no text to read")
    if ".git" in entries:
        _read_history(folder, app)
    else:
        app.unread.append("The history. This folder came without one")
    app.repos += SUBMODULE.findall(app.texts.get(".gitmodules", ""))
    app.repos = sorted({name for each in app.repos if (name := repo_name(each))})
    return app


def repo_name(address: str) -> str:
    """Return a repo's host and path, and leave out any password in its address."""
    match = REPO.fullmatch(address)
    return f"{match[1] or match[2]}/{match[3].strip('/')}" if match else ""


def _files_in(folder: Path, app: App) -> Iterator[Path]:
    """Name every file of the app's own, and note each folder that's passed over."""

    def note(error: OSError) -> None:
        place = Place(Path(error.filename).relative_to(folder).as_posix())
        app.unread.append(f"{place}, which can't be read")

    for root, folders, files in os.walk(folder, onerror=note):
        here = Path(root)
        own = sorted(set(folders) - SKIPPED)
        links = [name for name in own if (here / name).is_symlink()]
        for names, why in (
            (
                OTHERS.intersection(folders),
                "which holds other people's code or a build",
            ),
            (links, "which is a link to somewhere else"),
        ):
            for name in sorted(names):
                place = Place((here / name).relative_to(folder).as_posix())
                app.unread.append(f"{place}, {why}")
        folders[:] = own
        yield from (here / name for name in sorted(files))


def _read_file(path: Path, name: str, app: App) -> None:
    """Keep a file's text, or note why it wasn't read."""
    app.names.append(name)
    why = ""
    if path.is_symlink():
        why = "which is a link to somewhere else"
    elif not path.is_file():
        why = "which isn't an ordinary file"
    elif path.stat().st_size > BIGGEST:
        why = "which is over 1 MB"
    elif b"\0" in (held := path.read_bytes()):
        app.textless.append(name)
    else:
        app.texts[name] = held.decode("utf-8", errors="replace")
    if why:
        app.unread.append(f"{Place(name)}, {why}")


def _read_history(folder: Path, app: App) -> None:
    """Read where the repo goes, and each line that any commit added."""
    try:
        settings = git(folder, "config", "--local", "--list", "--null")
        app.repos = [
            found[1]
            for entry in settings.split("\0")
            if (found := REMOTE.fullmatch(entry))
        ]
        if git(folder, "rev-parse", "--is-shallow-repository").strip() == "true":
            app.unread.append("The older history. This copy holds only the newest part")
        skipped = (f":(exclude,glob)**/{name}/**" for name in sorted(SKIPPED))
        app.history = [
            Line(Place(line.path, f", in commit {line.commit[:7]}"), line.text)
            for line in read_lines(folder, ["--all", "--", ".", *skipped])
            if line.added
        ]
        app.unread.append("Folders of other people's code and builds in the history")
    except GitError:
        app.unread.append("The history. Git couldn't read it")
