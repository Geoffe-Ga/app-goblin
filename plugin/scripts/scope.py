"""Turn the choices from the scope slider into the plan.

    apply --folder APP --brief FILE   save the choices that a person pasted back

APP is the app's repo, or the folder where its planning files wait. SPEC.md then
holds only the chosen sizes, SCOPE.md lists the choices, and the rest goes to "Not
in this version". spec.json keeps every size, so the scope can be chosen again.

Exit codes: 0 saved, 1 nothing was saved, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.scope.brief import Brief, read_brief
from goblin.scope.pages import count, list_notes, list_risks, save_plan
from goblin.spec.data import SpecError, read_spec


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Turn the choices from the scope slider into the plan."
    )
    commands = parser.add_subparsers(required=True)
    applying = commands.add_parser("apply", help="save the choices, and cut the rest")
    applying.add_argument(
        "--folder", type=Path, required=True, help="the app's repo or folder"
    )
    applying.add_argument(
        "--brief",
        type=Path,
        required=True,
        help="a file with what the person pasted, exactly as it came",
    )
    applying.set_defaults(run=run_apply)
    return parser


def run_apply(options: argparse.Namespace) -> str:
    """Save the choices, and return what to tell the person."""
    text = options.brief.read_bytes().decode("utf-8")
    brief = read_brief(text, read_spec(options.folder))
    save_plan(options.folder, brief.scope)
    return report(brief)


def report(brief: Brief) -> str:
    """Say what was saved, and what still needs someone to read it."""
    scope = brief.scope
    said = (
        f"Saved in SCOPE.md and SPEC.md. The plan is about {count(scope.issues)}, and "
        f"the full spec was about {scope.spec.widest}."
    )
    parts = {
        "Tell them what these sizes leave open:": list_risks(scope),
        "They wrote this beside the sizes. Where it asks for something else, change "
        "spec.json and make the slider again:": [
            *list_notes(scope),
            *filter(None, scope.note.splitlines()),
        ],
        "This was in the paste too, and it isn't saved anywhere:": brief.rest,
    }
    lines = [
        "\n".join([title, *(f"- {line}" for line in held)])
        for title, held in parts.items()
        if held
    ]
    return "\n".join([said, *lines])


def main(arguments: list[str] | None = None) -> int:
    """Run one command, or say why nothing was saved."""
    options = build_parser().parse_args(arguments)
    try:
        print(options.run(options))
    except (SpecError, OSError, UnicodeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
