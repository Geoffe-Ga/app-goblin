"""Take an app from its repo to an address that people can open.

    prepare FOLDER   add the files that a web app needs to run on Railway

Exit codes: 0 done, 1 it wasn't done, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.deploy.prepare import CannotPrepareError, Settings, prepare
from goblin.github.repo import repo_name


def run_prepare(options: argparse.Namespace) -> list[str]:
    """Write the files that Railway needs, and say what comes next."""
    settings = Settings(
        app_name=options.app_name,
        repo=options.repo,
        server=options.server,
        branch=options.branch,
    )
    written = prepare(options.folder, settings, replace=options.replace)
    if not written:
        return ["The app already has every file that Railway needs."]
    return [
        *(f"Wrote {name}" for name in written),
        "Run the app's own checks, then send these files in a pull request.",
    ]


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Take an app from its repo to an address that people can open."
    )
    preparing = parser.add_subparsers(dest="command", required=True).add_parser(
        "prepare", help="add the files that a web app needs to run on Railway"
    )
    preparing.add_argument("folder", type=Path, help="a clone of the app's repo")
    preparing.add_argument("--app-name", required=True, help="its name on Railway")
    preparing.add_argument("--repo", type=repo_name, required=True, help="owner/name")
    preparing.add_argument(
        "--server", required=True, help="where the server is, like salon.server:app"
    )
    preparing.add_argument("--branch", default="main", help="the repo's main branch")
    preparing.add_argument(
        "--replace", action="store_true", help="replace files that differ"
    )
    preparing.set_defaults(run=run_prepare)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why it couldn't be done."""
    options = build_parser().parse_args(argv)
    try:
        lines = options.run(options)
    except CannotPrepareError as error:
        print(f"Nothing was written. {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"This stopped before it was done: {error}", file=sys.stderr)
        return 1
    print(*lines, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
