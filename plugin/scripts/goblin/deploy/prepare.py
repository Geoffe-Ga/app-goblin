"""Give a web app the files it needs to run on Railway.

The app is a Python server with TypeScript pages, laid out the way repo setup
leaves it: everything at the top, or a folder for each side. Nothing is written
until everything that the container needs is there.
"""

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from goblin.deploy import backup
from goblin.deploy.shared import HEALTH

TEMPLATES = Path(__file__).resolve().parents[3] / "templates" / "railway"
# These files show which folder holds the server, and which one the pages.
SERVER_FILE, PAGES_FILE = "requirements.txt", "package.json"
FOLDER = re.compile(r"(?!(?:docs|node_modules|tests)$)[A-Za-z0-9][\w.-]*", re.ASCII)

SERVER = re.compile(
    r"(?P<package>[a-z]\w*)(?P<rest>(?:\.[a-z_]\w*)+):(?P<name>[A-Za-z_]\w*)", re.ASCII
)
APP_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,49}")
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}")
CHANGE = re.compile(r"[\w./=:-]+(?: [\w./=:-]+)*", re.ASCII)
# A line of a template that's only for an app with a database, or one without.
CHOICE = re.compile(r"(?m)^(?:#|//)db(?P<sign>[+-])(?: |(?=\n))(?P<line>.*\n)")
CHANGER = "scripts/change_database.py"
PRETTIER_WIDTH = 80
RUNS_IT = re.compile(r"(?im)^(?:uvicorn|fastapi\[standard\])(?![\w-])")
SERVES_FILES = re.compile(r"(?im)^(?:starlette|fastapi)(?![\w-])")


class CannotPrepareError(Exception):
    """The app can't be made ready, and nothing was written. The message says why."""


@dataclass(frozen=True)
class Settings:
    """What differs from one app to the next. Each part is checked when it's made."""

    app_name: str
    repo: str
    server: str
    branch: str = "main"
    # What changes the database, like "alembic upgrade head". Empty without one.
    change: str = ""

    def __post_init__(self) -> None:
        """Refuse what could change the meaning of a file it's written into."""
        for pattern, value, problem in (
            (SERVER, self.server, "Write the server like salon.server:app."),
            (APP_NAME, self.app_name, "Use letters, digits and spaces in the name."),
            (BRANCH, self.branch, "The main branch has a name this can't use."),
            (CHANGE, self.change or "none", "Write one plain command, with no quotes."),
        ):
            if not pattern.fullmatch(value):
                raise CannotPrepareError(problem)

    @property
    def module(self) -> str:
        """Return the module that holds the server, like salon.server."""
        return self.server.partition(":")[0]

    @property
    def package(self) -> str:
        """Return the folder that holds the server's code."""
        return self.module.partition(".")[0]


@dataclass(frozen=True)
class Layout:
    """Where each side of the app is. It's empty at the top, or like "backend/"."""

    server: str = ""
    pages: str = ""


TOP = Layout()


def find_layout(app: Path) -> Layout:
    """Find both sides of the app, at the top or one folder down.

    Raises:
        CannotPrepareError: More than one folder could be the one.
    """
    homes = {name: _find_homes(app, name) for name in (SERVER_FILE, PAGES_FILE)}
    if unclear := [
        f"More than one folder has a {name}: {', '.join(found)}. "
        "Put the app's own at the top, or the others further down."
        for name, found in homes.items()
        if len(found) > 1
    ]:
        raise CannotPrepareError("\n".join(unclear))
    return Layout(*("".join(found) for found in homes.values()))


def _find_homes(app: Path, name: str) -> list[str]:
    """Return each place that could be the one, and only the top if it's there."""
    if (app / name).is_file():
        return [""]
    folders = sorted(path.parent.name for path in app.glob(f"*/{name}"))
    return [f"{folder}/" for folder in folders if FOLDER.fullmatch(folder)]


def render(settings: Settings, layout: Layout = TOP) -> dict[str, str]:
    """Return each file's place in the app and its text."""
    values = {
        "__SERVER_FOLDER__": layout.server,
        "__PAGES_FOLDER__": layout.pages,
        "__APP_NAME__": settings.app_name,
        "__REPO__": settings.repo,
        "__BRANCH__": settings.branch,
        "__PACKAGE__": settings.package,
        "__SERVER_MODULE__": settings.module,
        "__SERVER_NAME__": settings.server.partition(":")[2],
        "__PRE_DEPLOY__": _pre_deploy(settings.change),
    }
    places = {
        "Dockerfile.tmpl": "Dockerfile",
        "dockerignore.tmpl": ".dockerignore",
        "railway.ts.tmpl": ".railway/railway.ts",
        "online.py.tmpl": f"{layout.server}{settings.package}/online.py",
        "test_banner/stage.py.tmpl": f"{layout.server}{settings.package}/stage.py",
        "test_online.py.tmpl": f"{layout.server}tests/test_online.py",
    }
    # One pass, so a value that looks like a blank is never filled in itself.
    blank = re.compile("|".join(values))
    files = {
        place: blank.sub(
            lambda found: values[found[0]],
            _choose((TEMPLATES / template).read_text("utf-8"), bool(settings.change)),
        )
        for template, place in places.items()
    }
    if settings.change:
        files[CHANGER] = Path(backup.__file__).read_text(encoding="utf-8")
    return files


def _choose(template: str, has_database: bool) -> str:
    """Keep the lines that are for this app, and drop the ones that aren't."""
    kept = "+" if has_database else "-"
    return CHOICE.sub(
        lambda found: found["line"] if found["sign"] == kept else "", template
    )


def _pre_deploy(change: str) -> str:
    """Return the setting's value, on a line of its own where prettier wants that."""
    value = f'"python {CHANGER} {change}"'
    fits = len(f"    preDeploy: {value},") <= PRETTIER_WIDTH
    return f" {value}" if fits else f"\n      {value}"


def find_gaps(app: Path, settings: Settings, layout: Layout = TOP) -> Iterator[str]:
    """Name each thing that the container would miss."""
    if (app / CHANGER).exists() and not settings.change:
        yield f"This app has a {CHANGER}. Say what changes its database."
    server, pages = layout.server + SERVER_FILE, layout.pages + PAGES_FILE
    needed = (server, pages, f"{layout.pages}package-lock.json")
    missing = [name for name in needed if not (app / name).is_file()]
    for name in missing:
        yield f"There's no {name}."
    if pages not in missing and not _builds_pages(app / pages):
        yield f'{pages} has no "build" script, so there are no pages to show.'
    if server not in missing:
        yield from _missing_packages(app, server)
    yield from _missing_server(app / layout.server, settings)


def _missing_server(home: Path, settings: Settings) -> Iterator[str]:
    """Name what the server lacks, in the folder that holds its side of the app."""
    module = home / settings.module.replace(".", "/")
    if not (module.with_suffix(".py").is_file() or (module / "__init__.py").is_file()):
        yield f"There's no {settings.module} to run."
    elif not _answers_health(home / settings.package):
        yield (
            f'No Python file in {settings.package} has "{HEALTH}" in it. Add that '
            "address to the server, and let it say that the app is up. If it's put "
            "together from parts, write it out once."
        )


def prepare(app: Path, settings: Settings, *, replace: bool = False) -> list[str]:
    """Write the files, and return the ones that changed.

    Raises:
        CannotPrepareError: Something is missing or in the way.
        OSError: A file can't be read or written.
    """
    layout = find_layout(app)
    if gaps := [*find_gaps(app, settings, layout)]:
        raise CannotPrepareError("\n".join(gaps))
    files = {name: text.encode() for name, text in render(settings, layout).items()}
    _refuse_links(app.resolve(), files)
    changed = _find_changes(app, files, replace=replace)
    for name in changed:
        (app / name).parent.mkdir(parents=True, exist_ok=True)
        (app / name).write_bytes(files[name])
    return changed


def _refuse_links(home: Path, names: Iterable[str]) -> None:
    """Stop at a link, because it can lead anywhere on this computer."""
    if linked := [name for name in names if (home / name).resolve() != home / name]:
        raise CannotPrepareError(f"{', '.join(linked)} is behind a link.")


def _find_changes(app: Path, files: dict[str, bytes], *, replace: bool) -> list[str]:
    """Name the files to write, and refuse to write over a different one."""
    there = {name: _read(app / name) for name in files}
    changed = [name for name, text in files.items() if there[name] != text]
    differ = [name for name in changed if there[name] is not None]
    if differ and not replace:
        raise CannotPrepareError(
            f"Already there, and different: {', '.join(differ)}. Show the person "
            "what would change, and add --replace after their yes."
        )
    return changed


def _read(path: Path) -> bytes | None:
    """Return what a file holds, or None when it isn't there."""
    return path.read_bytes() if path.exists() else None


def _builds_pages(package: Path) -> bool:
    """Say whether npm knows how to build the pages."""
    try:
        return bool(json.loads(package.read_bytes())["scripts"]["build"])
    except (ValueError, KeyError, TypeError):
        return False


def _missing_packages(app: Path, requirements: str) -> Iterator[str]:
    """Name what the container needs and pip wouldn't install."""
    listed = (app / requirements).read_text(encoding="utf-8")
    for pattern, names, job in (
        (RUNS_IT, "uvicorn", "runs the server"),
        (SERVES_FILES, "fastapi or starlette", "shows the pages"),
    ):
        if not pattern.search(listed):
            yield f"No line of {requirements} starts with {names}, which {job}."


def _answers_health(package: Path) -> bool:
    """Look for the health check in the server's code."""
    address = re.compile(rf"""["']{HEALTH}["']""")
    return any(
        address.search(path.read_text(encoding="utf-8", errors="replace"))
        for path in package.rglob("*.py")
    )
