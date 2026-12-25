"""Find an app's planning files, in a folder here or in a repo on GitHub."""

import base64
import re
from collections.abc import Iterable, Iterator
from http import HTTPStatus
from pathlib import Path, PurePosixPath
from typing import Any

from goblin.github.client import Client, GitHubError
from goblin.github.repo import look_at_repo
from goblin.state.steps import Found

PLANNING_FOLDER = "docs/goblin"
# The server's list has no LAUNCH.md. It takes "launched" as a fact of its own.
PLANNING_FILES = (
    "IDEA.md",
    "DECISIONS.md",
    "SPEC.md",
    "SCOPE.md",
    "DESIGN.md",
    "LAUNCH.md",
)

# The interview adds this section to IDEA.md. The words around "interview" are a
# short list, because an idea can be about interviews.
ANSWERS = re.compile(
    r"^##[ \t]+(?:(?:the|first|second)[ \t]+)?interview(?:[ \t]+answers)?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)

# The interview's answers sit under this heading until the person agrees to them.
WAITING = "## Interview answers, waiting for a yes"
WAITS = re.compile(rf"^{re.escape(WAITING)}(?=\r?$)", re.MULTILINE)

# decisions.py puts each sheet, and the goblin's own small choices, between marks.
WRITTEN = re.compile(
    r"^<!-- (?P<name>.+), written by decisions\.py -->(?P<part>.*?)"
    r"^<!-- end of (?P=name), fingerprint [0-9a-f]+ -->",
    re.DOTALL | re.MULTILINE,
)
OF_A_SHEET = "sheet "
CHOSEN = re.compile(
    r"^\*\*(?!Not settled: no answer\*\*).+\*\* \(`[a-z0-9-]+`\)\r?$", re.MULTILINE
)
OWN_WORDS = re.compile(r"^(?!# )[ \t]*\S", re.MULTILINE)

# What the app would hold that could hurt people, and how far the advice on it is.
SENSITIVE = re.compile(
    r"^- \*\*A\d+\. Sensitive data:\*\* (?P<words>.+ Advice: (?P<advice>[a-z ]+)\.)",
    re.MULTILINE,
)

# An app shows itself in its first two levels: a file that lists its packages, or
# code. Loose web pages don't count, because decision sheets are web pages.
APP_FILES = frozenset(
    {
        "Cargo.toml",
        "Dockerfile",
        "Gemfile",
        "build.gradle",
        "build.gradle.kts",
        "composer.json",
        "go.mod",
        "index.html",
        "package.json",
        "pom.xml",
        "pubspec.yaml",
        "pyproject.toml",
        "requirements.txt",
    }
)
CODE = re.compile(
    r".+\.(?:c|cpp|cs|dart|go|java|jsx?|kt|php|py|rb|rs|svelte|swift|tsx?|vue)"
)
LEVELS = 2


def look_in_folder(folder: Path) -> Found:
    """Read the planning files in docs/goblin, or loose in the folder itself.

    Raises:
        OSError: The folder isn't there, or can't be read.
    """
    # Listing it first makes a wrong path fail, where asking for one file wouldn't.
    names = {path.name for path in folder.iterdir()}
    kept = folder / PLANNING_FOLDER
    if not kept.is_dir():
        kept = folder
    files = frozenset(name for name in PLANNING_FILES if _holds_words(kept / name))
    idea, page = (
        (kept / name).read_bytes() if name in files else b""
        for name in ("IDEA.md", "DECISIONS.md")
    )
    half_built = _unplanned(files) and _holds_code(_paths_in(folder))
    return Found(
        files,
        _has_answers(idea),
        ".git" in names,
        half_built,
        _waits(idea),
        _sensitive(idea),
        picks_wait=_has_no_pick(page),
    )


def look_in_repo(client: Client, repo: str) -> Found:
    """Read the planning files on a repo's default branch.

    Raises:
        OutOfReachError: There is no such repo, or no access to it.
        GitHubError: GitHub failed in another way.
    """
    if look_at_repo(client, repo)["empty"]:
        return Found()
    address = f"/repos/{repo}/contents/{PLANNING_FOLDER}"
    files = _files_on_github(client, address)
    idea, page = (
        bytes_on_github(client, f"{address}/{name}") if name in files else b""
        for name in ("IDEA.md", "DECISIONS.md")
    )
    half_built = _unplanned(files) and _holds_code(_paths_on_github(client, repo))
    return Found(
        files,
        _has_answers(idea),
        True,
        half_built,
        _waits(idea),
        _sensitive(idea),
        picks_wait=_has_no_pick(page),
    )


def _unplanned(files: frozenset[str]) -> bool:
    """Say whether no goblin planned this. A stray SPEC.md can be the app's own."""
    return files.isdisjoint({"IDEA.md", "DECISIONS.md"})


def _holds_code(paths: Iterable[str]) -> bool:
    """Say whether any of these files, named from the top, belongs to an app."""
    found = (PurePosixPath(path) for path in paths)
    return any(
        path.name in APP_FILES or CODE.fullmatch(path.name)
        for path in found
        if len(path.parts) <= LEVELS and not path.parts[0].startswith(".")
    )


def _paths_in(folder: Path) -> Iterator[str]:
    """Name the files in a folder and in the folders right under it."""
    for path in folder.iterdir():
        if path.name.startswith("."):
            continue
        inside = path.iterdir() if path.is_dir() else (path,)
        yield from (
            each.relative_to(folder).as_posix() for each in inside if each.is_file()
        )


def _holds_words(path: Path) -> bool:
    """Say whether a file is there with something in it."""
    return path.is_file() and path.stat().st_size > 0


def _has_answers(idea: bytes) -> bool:
    """Say whether IDEA.md has a section for the interview."""
    text = idea.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return ANSWERS.search(text) is not None


def _waits(idea: bytes) -> bool:
    """Say whether IDEA.md has answers that the person hasn't agreed to yet."""
    return WAITS.search(idea.decode("utf-8", errors="replace")) is not None


def _has_no_pick(page: bytes) -> bool:
    """Say whether decisions.py wrote DECISIONS.md before the person chose anything.

    The goblin lists its own small choices there, often before anyone has seen the
    sheet. A sheet where every question was skipped waits too. "Ask me later" is an
    answer, and so is anything that a person wrote around those parts.
    """
    text = page.decode("utf-8", errors="replace")
    written = [*WRITTEN.finditer(text)]
    return bool(written) and not (
        OWN_WORDS.search(WRITTEN.sub("", text))
        or any(
            each["name"].startswith(OF_A_SHEET) and CHOSEN.search(each["part"])
            for each in written
        )
    )


def _sensitive(idea: bytes) -> str | None:
    """Return what IDEA.md says about sensitive data, if the app would hold any."""
    found = SENSITIVE.search(idea.decode("utf-8", errors="replace"))
    return found["words"] if found else None


def _files_on_github(client: Client, address: str) -> frozenset[str]:
    """List the planning files in the repo's folder, which may not exist."""
    try:
        listed = client.request("GET", address)
    except GitHubError as error:
        # The repo was reached a moment ago, so only the folder is missing.
        if error.status == HTTPStatus.NOT_FOUND:
            return frozenset()
        raise
    if not isinstance(listed, list):
        raise GitHubError(HTTPStatus.OK, f"{PLANNING_FOLDER} isn't a folder")
    return frozenset(
        entry["name"]
        for entry in listed
        if isinstance(entry, dict)
        and entry.get("type") == "file"
        and entry.get("name") in PLANNING_FILES
        and entry.get("size")
    )


def files_on_github(client: Client, repo: str) -> dict[str, str]:
    """Return every file on the default branch, with git's hash of its bytes.

    GitHub cuts the list of a huge repo short, so a file that isn't in it may
    still be there.
    """
    return _tree(client, f"/repos/{repo}/git/trees/HEAD?recursive=1")


def _paths_on_github(client: Client, repo: str) -> Iterator[str]:
    """Name the files at the top, and only then every other one.

    The top is never cut short, and it's usually enough.
    """
    yield from _tree(client, f"/repos/{repo}/git/trees/HEAD")
    yield from files_on_github(client, repo)


def _tree(client: Client, address: str) -> dict[str, str]:
    """Read one of git's lists of files, and leave its folders out."""
    tree = client.request("GET", address)
    try:
        return {
            each["path"]: each["sha"] for each in tree["tree"] if each["type"] == "blob"
        }
    except (KeyError, TypeError) as error:
        raise GitHubError(HTTPStatus.OK, "can't read the list of files") from error


def bytes_on_github(client: Client, address: str) -> bytes:
    """Return what one file on GitHub holds."""
    name = address.rsplit("/", 1)[-1]
    answer: Any = client.request("GET", address)
    try:
        # GitHub breaks the text into lines, which the decoder skips.
        held = base64.b64decode(answer["content"])
    except (KeyError, TypeError, ValueError) as error:
        raise GitHubError(HTTPStatus.OK, f"can't read {name} in it") from error
    if not held:
        # GitHub leaves the text out of a file over 1 MB.
        raise GitHubError(HTTPStatus.OK, f"{name} is empty or too big to read")
    return held
