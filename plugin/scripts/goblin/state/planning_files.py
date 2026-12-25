"""Keep planning files safe before there's a repo, and move them into it.

They wait in a folder that outlasts the chat. Copying them into the repo leaves
the waiting copies alone. Those go only when GitHub holds the same bytes.
"""

import hashlib
import re
from pathlib import Path

from goblin.github.client import Client
from goblin.state.look import PLANNING_FILES, PLANNING_FOLDER, files_on_github

# Duet gives each channel this folder. Nothing else in a session lasts.
CHANNEL_FOLDER = Path("/mnt/project-files")
APP_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
LONGEST_NAME = 60


class PlanningFilesError(Exception):
    """The files can't be moved safely, so nothing was changed."""


def waiting_folder(app: str, channel: Path = CHANNEL_FOLDER) -> Path | None:
    """Make the folder where an app's files wait, or return None for the chat.

    Raises:
        PlanningFilesError: The name could lead to another folder.
    """
    if len(app) > LONGEST_NAME or not APP_NAME.fullmatch(app):
        raise PlanningFilesError(
            "Name the app in small letters, digits and single hyphens, "
            f"with {LONGEST_NAME} characters at most."
        )
    if not channel.is_dir():
        return None
    folder = channel / app
    (folder / PLANNING_FOLDER).mkdir(parents=True, exist_ok=True)
    return folder


def read_waiting(folder: Path) -> dict[str, bytes]:
    """Return every waiting file, named as it will be in the repo.

    Raises:
        PlanningFilesError: There are none, or one is a link.
        OSError: A file can't be read.
    """
    paths = _waiting_paths(folder)
    for path in paths.values():
        # A link could bring any file on this computer into the repo.
        if path.is_symlink():
            raise PlanningFilesError(f"{path} is a link. Put the file itself there.")
    files = {name: path.read_bytes() for name, path in paths.items()}
    if not files:
        raise PlanningFilesError(f"No planning files are waiting in {folder}.")
    return files


def copy_into_clone(folder: Path, clone: Path) -> list[str]:
    """Copy the waiting files into a clone of the repo, and read them back.

    Returns:
        The files that are now in the clone, new or already there.

    Raises:
        PlanningFilesError: The clone isn't one, or holds a different version.
        OSError: A file can't be read or written.
    """
    if not (clone / ".git").exists():
        raise PlanningFilesError(f"{clone} isn't a clone of a repo.")
    files = read_waiting(folder)
    new = {name: held for name, held in files.items() if not _there(clone / name)}
    _refuse_differences(clone, {name: files[name] for name in files.keys() - new})
    for name, held in new.items():
        (clone / name).parent.mkdir(parents=True, exist_ok=True)
        with (clone / name).open("xb") as copy:
            copy.write(held)
    _refuse_differences(clone, new)
    return sorted(files)


def clear_waiting(client: Client, repo: str, folder: Path) -> list[str]:
    """Remove the waiting copies, once GitHub holds every one of them.

    Returns:
        The files that were removed.

    Raises:
        PlanningFilesError: At least one isn't on the default branch as it is here.
        GitHubError: GitHub failed.
        OSError: A file can't be read or removed.
    """
    if (folder / ".git").exists():
        raise PlanningFilesError(f"{folder} is a repo. Its files aren't waiting.")
    files = read_waiting(folder)
    on_github = files_on_github(client, repo)
    unproven = [
        name for name in sorted(files) if on_github.get(name) != git_hash(files[name])
    ]
    if unproven:
        raise PlanningFilesError(
            f"Kept every copy. {repo} doesn't hold the same {', '.join(unproven)}."
        )
    paths = _waiting_paths(folder)
    for name in files:
        paths[name].unlink()
    return sorted(files)


def git_hash(content: bytes) -> str:
    """Return the name git gives to these exact bytes."""
    header = f"blob {len(content)}\0".encode()
    return hashlib.sha1(header + content, usedforsecurity=False).hexdigest()


def _waiting_paths(folder: Path) -> dict[str, Path]:
    """Find what's in docs/goblin, or the planning files loose in the folder."""
    kept = folder / PLANNING_FOLDER
    if kept.is_dir():
        paths = [path for path in sorted(kept.rglob("*")) if not _plain_folder(path)]
        return {path.relative_to(folder).as_posix(): path for path in paths}
    loose = {name: folder / name for name in PLANNING_FILES}
    return {
        f"{PLANNING_FOLDER}/{name}": path
        for name, path in loose.items()
        if _there(path)
    }


def _plain_folder(path: Path) -> bool:
    """Say whether this is a folder, and not a link to one."""
    return path.is_dir() and not path.is_symlink()


def _there(path: Path) -> bool:
    """Say whether anything has this name, a broken link included."""
    return path.exists() or path.is_symlink()


def _refuse_differences(clone: Path, files: dict[str, bytes]) -> None:
    """Stop when a file in the clone isn't the waiting one, byte for byte."""
    different = [
        name
        for name, held in sorted(files.items())
        if not (clone / name).is_file() or (clone / name).read_bytes() != held
    ]
    if different:
        raise PlanningFilesError(
            f"{clone} already has a different {', '.join(different)}. "
            "Ask the person which one to keep."
        )
