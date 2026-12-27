"""Keep an app's planning files safe until its repo holds them.

    place APP                     where they wait: a folder, or the chat
    rename --from FOLDER --to APP  give that folder another name
    copy --from FOLDER --to CLONE  copy them into a clone of the repo
    clear --from FOLDER --repo R   remove the waiting copies GitHub already has

Exit codes: 0 done, 1 nothing was removed or replaced, and why, 2 wrong command.
"""

import argparse
import os
import sys
from pathlib import Path

from goblin.github.client import API, Client, GitHubError
from goblin.github.repo import repo_name
from goblin.state.planning_files import (
    CHANNEL_FOLDER,
    PlanningFilesError,
    clear_waiting,
    copy_into_clone,
    rename_waiting,
    waiting_folder,
)

IN_THE_CHAT = (
    "There's no folder that lasts here. Keep the files in the chat: "
    "attach each one, and attach it again whenever it changes."
)
NO_KEY = "No GitHub key. Set GH_TOKEN first."


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(
        description="Keep an app's planning files safe until its repo holds them."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    place = commands.add_parser("place", help="say where an app's files wait")
    place.add_argument("app", help="a short name, like salon-booking")
    rename = commands.add_parser("rename", help="give that folder another name")
    copy = commands.add_parser("copy", help="copy the files into a clone")
    clear = commands.add_parser("clear", help="remove copies that GitHub has")
    for command in (rename, copy, clear):
        command.add_argument(
            "--from", dest="folder", type=Path, required=True, help="the app's folder"
        )
    rename.add_argument("--to", dest="app", required=True, help="the new name")
    copy.add_argument("--to", dest="clone", type=Path, required=True, help="the clone")
    clear.add_argument("--repo", type=repo_name, required=True, help="owner/name")
    return parser


def run(options: argparse.Namespace, api: str, channel: Path) -> str:
    """Run one command and return what to print."""
    if options.command == "place":
        folder = waiting_folder(options.app, channel)
        return str(folder) if folder else IN_THE_CHAT
    if options.command == "rename":
        return str(rename_waiting(options.folder, options.app, channel))
    if options.command == "copy":
        names = copy_into_clone(options.folder, options.clone)
        return "In the clone, byte for byte:\n" + "\n".join(names)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        raise PlanningFilesError(NO_KEY)
    names = clear_waiting(Client(key, api), options.repo, options.folder)
    return f"On {options.repo}, and no longer waiting:\n" + "\n".join(names)


def main(
    argv: list[str] | None = None, api: str = API, channel: Path = CHANNEL_FOLDER
) -> int:
    """Run one command, or say why nothing was removed or replaced."""
    options = build_parser().parse_args(argv)
    try:
        print(run(options, api, channel))
    except (PlanningFilesError, GitHubError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
