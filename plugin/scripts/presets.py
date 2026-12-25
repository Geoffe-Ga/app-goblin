"""Save the sizes of an app under a name, and use them in another one.

    list                          name each preset, and its size for each feature
    save NAME --folder APP        save the sizes they chose for this app
    load NAME --folder APP        give this app the same sizes, where it has the feature

APP is the app's repo, or the folder where its planning files wait. The presets are in
the person's private repo with the list of their apps. Loading one makes SPEC.md and
SCOPE.md again, so the scope needs a yes after it.

Exit codes: 0 done, 1 nothing changed, and why, 2 wrong command, 3 repo out of reach.
"""

import argparse
import os
import sys
from pathlib import Path

from goblin.github.client import API, Client, HelperError
from goblin.scope.choices import read_scope, scope_path
from goblin.scope.pages import save_plan
from goblin.scope.presets import load_preset, read_presets, save_preset, start_scope
from goblin.spec.data import SpecError, read_spec
from scope import report


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Save the sizes of an app under a name, and use them in another."
    )
    commands = parser.add_subparsers(required=True)
    listing = commands.add_parser("list", help="name each preset, and what's in it")
    listing.set_defaults(run=run_list)
    saving = commands.add_parser("save", help="save the sizes they chose")
    saving.add_argument(
        "--replace", action="store_true", help="after their yes, if the name is taken"
    )
    saving.set_defaults(run=run_save)
    loading = commands.add_parser("load", help="give this app the same sizes")
    loading.set_defaults(run=run_load)
    for command in (saving, loading):
        command.add_argument("name", help='what they call it, like "weekend version"')
        command.add_argument(
            "--folder", type=Path, required=True, help="the app's repo or folder"
        )
    return parser


def run_list(client: Client, _: argparse.Namespace) -> str:
    """Name each preset, with its sizes."""
    lines = [
        f"- {name}: " + ", ".join(f"{each} {stop}" for each, stop in sizes.items())
        for name, sizes in read_presets(client).items()
    ]
    return "\n".join(lines) or "There are no presets yet."


def run_save(client: Client, options: argparse.Namespace) -> str:
    """Save this app's sizes."""
    scope = read_scope(options.folder, read_spec(options.folder))
    name = save_preset(client, options.name, scope, replace=options.replace)
    return f'Saved "{name}", with a size for {len(scope.choices)} features.'


def run_load(client: Client, options: argparse.Namespace) -> str:
    """Use a preset here, and say what doesn't fit."""
    spec = read_spec(options.folder)
    has_scope = scope_path(options.folder).exists()
    before = read_scope(options.folder, spec) if has_scope else start_scope(spec)
    loaded = load_preset(read_presets(client), options.name, before)
    save_plan(options.folder, loaded.scope)
    said = [report(loaded.scope)]
    if loaded.skipped:
        skipped = "\n".join(f"- {each}" for each in loaded.skipped)
        said.append(f"The preset has these too, and this app doesn't:\n{skipped}")
    return "\n".join(said)


def main(arguments: list[str] | None = None, api: str = API) -> int:
    """Run one command, or say why nothing changed."""
    options = build_parser().parse_args(arguments)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    try:
        print(options.run(Client(key, api), options))
    except HelperError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    except (SpecError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
