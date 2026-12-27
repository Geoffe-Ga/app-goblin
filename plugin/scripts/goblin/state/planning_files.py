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
    """The files can't be moved safely. Nothing was replaced or removed."""


def waiting_folder(app: str, channel: Path = CHANNEL_FOLDER) -> Path | None:
    """Make the folder where an app's files wait, or return None for the chat.

    Raises:
        PlanningFilesError: The name could lead to another folder.
    """
    _check_name(app)
    if not channel.is_dir():
        return None
    folder = channel / app
    (folder / PLANNING_FOLDER).mkdir(parents=True, exist_ok=True)
    return folder


def rename_waiting(folder: Path, name: str, channel: Path = CHANNEL_FOLDER) -> Path:
    """Give an app's folder another name, with everything in it.

    Raises:
        PlanningFilesError: It isn't a folder where an app's files wait, the name
            could lead to another folder, or something has that name already.
        OSError: The folder can't be renamed.
    """
    _check_name(name)
    # Anything else in the channel's folder may belong to somebody else's work.
    if (
        folder.resolve().parent != channel.resolve()
        or not (folder / PLANNING_FOLDER).is_dir()
    ):
        raise PlanningFilesError(f'{folder} isn\'t a folder that "place" made.')
    if (folder / ".git").exists():
        raise PlanningFilesError(f"{folder} is a repo. Rename it on GitHub.")
    new = channel / name
    if new.exists():
        raise PlanningFilesError(f"{new} is there already. Pick another name.")
    return folder.rename(new)


def _check_name(app: str) -> None:
    """Refuse a name that isn't a plain folder's.

    Raises:
        PlanningFilesError: It could lead to another folder.
    """
    if len(app) > LONGEST_NAME or not APP_NAME.fullmatch(app):
        raise PlanningFilesError(
            "Name the app in small letters, digits and single hyphens, "
            f"with {LONGEST_NAME} characters at most."
        )


def read_waiting(folder: Path) -> dict[str, bytes]:
    """Return every waiting file, named as it will be in the repo.

    Raises:
        PlanningFilesError: There are none, or one is a link.
        OSError: A file can't be read.
    """
    paths = _waiting_paths(folder)
    for path in paths.values():
        # A link could bring any file on this computer into the repo.
        if _behind_a_link(folder, path):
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
    _refuse_clashes(clone, files)
    for name, held in files.items():
        if not (clone / name).exists():
            write_new(clone / name, held)
    if broken := _differences(clone, files):
        raise PlanningFilesError(
            f"{', '.join(broken)} didn't arrive whole in {clone}. "
            "Delete that copy and run this again. The waiting one is safe."
        )
    return sorted(files)


def write_new(path: Path, held: bytes) -> None:
    """Write a file that isn't there yet, and the folders above it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as copy:
        copy.write(held)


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
        if path.exists() or path.is_symlink()
    }


def _plain_folder(path: Path) -> bool:
    """Say whether this is a folder, and not a link to one."""
    return path.is_dir() and not path.is_symlink()


def _behind_a_link(top: Path, path: Path) -> bool:
    """Say whether a link anywhere under the top leads this path elsewhere."""
    return path.resolve() != top.resolve() / path.relative_to(top)


def _refuse_clashes(clone: Path, files: dict[str, bytes]) -> None:
    """Stop before anything is written if one file can't go where it should."""
    linked = [name for name in sorted(files) if _behind_a_link(clone, clone / name)]
    if linked:
        raise PlanningFilesError(f"A link in {clone} leads {linked[0]} elsewhere.")
    there = {name: held for name, held in files.items() if (clone / name).exists()}
    if different := _differences(clone, there):
        raise PlanningFilesError(
            f"{clone} already has a different {', '.join(different)}. "
            "Ask the person which one to keep."
        )


def _differences(clone: Path, files: dict[str, bytes]) -> list[str]:
    """Name the files in the clone that aren't these, byte for byte."""
    return [
        name
        for name, held in sorted(files.items())
        if not (clone / name).is_file() or (clone / name).read_bytes() != held
    ]
