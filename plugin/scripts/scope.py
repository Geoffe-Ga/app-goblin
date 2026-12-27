"""Turn the choices from the scope slider into the plan.

    apply --folder APP --brief FILE              save the choices they pasted back
    change --folder APP --feature ID --size Lean  set a feature after that
    settle --folder APP --feature ID --how TEXT   say what was done about their note

APP is the app's repo, or the folder where its planning files wait. SPEC.md then
holds only the chosen sizes, SCOPE.md lists the choices, and the rest goes to "Not
in this version". spec.json keeps every size, so the scope can be chosen again.

Settling a note can take a change in spec.json. The choices then stay, as long as only
the sizes of that feature changed, and of each one named with --changed. A feature that
came in after they chose gets its size with change. Name more than one by giving
--feature and --size again.

Exit codes: 0 saved, 1 nothing was saved, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.scope.brief import read_brief
from goblin.scope.choices import Scope, change, read_scope, settle
from goblin.scope.pages import (
    list_breaks,
    list_changed,
    list_leaving,
    list_open_notes,
    list_risks,
    list_short,
    list_untouched,
    save_plan,
    say_start,
)
from goblin.scope.words import count
from goblin.spec.data import SpecError, read_spec
from goblin.spec.stops import STOPS
from goblin.spec.words import one_line

ONE_EACH = "Give each --feature one --size, in the same order. Nothing was saved."


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Turn the choices from the scope slider into the plan."
    )
    commands = parser.add_subparsers(required=True)
    applying = commands.add_parser("apply", help="save the choices, and cut the rest")
    changing = commands.add_parser("change", help="set a feature to another size")
    settling = commands.add_parser("settle", help="say what was done about a note")
    for command in (applying, changing, settling):
        command.add_argument(
            "--folder", type=Path, required=True, help="the app's repo or folder"
        )
    applying.add_argument(
        "--brief",
        type=Path,
        required=True,
        help="a file with what the person pasted, exactly as it came",
    )
    applying.set_defaults(run=run_apply)
    changing.add_argument(
        "--feature", action="append", required=True, help="its ID in SPEC.md"
    )
    changing.add_argument(
        "--size", action="append", required=True, choices=STOPS, help="for that feature"
    )
    changing.set_defaults(run=run_change)
    settling.add_argument(
        "--feature", help="its ID, or leave it out for the note below the sliders"
    )
    settling.add_argument("--how", required=True, help="what was done, in a sentence")
    for command in (changing, settling):
        command.add_argument(
            "--changed",
            action="append",
            default=[],
            metavar="ID",
            help="another feature whose sizes changed for what they asked",
        )
    settling.set_defaults(run=run_settle)
    return parser


def run_apply(options: argparse.Namespace) -> str:
    """Save the choices, and return what to tell the person."""
    text = options.brief.read_bytes().decode("utf-8")
    brief = read_brief(text, read_spec(options.folder))
    save_plan(options.folder, brief.scope)
    return report(brief.scope, brief.rest)


def run_change(options: argparse.Namespace) -> str:
    """Set each feature to the size the person asked for in the chat.

    Raises:
        SpecError: A feature has no size, or the choices don't fit the spec.
    """
    named = tuple(options.feature)
    if len(named) != len(options.size):
        raise SpecError(ONE_EACH)
    changed = (*options.changed, *named)
    scope = read_scope(options.folder, read_spec(options.folder), changed, named)
    for feature, size in zip(named, options.size, strict=True):
        scope = change(scope, feature, size)
    save_plan(options.folder, scope)
    return report(scope)


def run_settle(options: argparse.Namespace) -> str:
    """Keep the choices, and say beside a note what was done about it."""
    changed = (*options.changed, *filter(None, [options.feature]))
    before = read_scope(options.folder, read_spec(options.folder), changed)
    scope = settle(before, options.feature, one_line(options.how))
    save_plan(options.folder, scope)
    return report(scope)


def report(scope: Scope, rest: tuple[str, ...] = ()) -> str:
    """Say what was saved, and what still needs someone to read it."""
    said = (
        f"Saved in SCOPE.md and SPEC.md. The plan is about {count(scope.issues)}, and "
        f"the full spec was about {scope.spec.widest}."
    )
    parts = {
        f"Nobody touched these sliders, so each size is {say_start(scope)}. Say so "
        "when you ask for the yes:": list_untouched(scope),
        "The sizes of these features changed after they chose. Say what's new in "
        "each one when you ask for the yes:": list_changed(scope),
        "The app does this today, and it would go. Name each one when you ask for the "
        "yes:": list_leaving(scope),
        "These sizes are smaller than what they asked for. Say so first when you ask "
        "for the yes:": list_short(scope),
        "These sizes break something they keep. Ask which way out they want, and set "
        "it with the change command:": list_breaks(scope),
        "Tell them what these sizes leave open:": list_risks(scope),
        "They wrote this, and nobody settled it yet. Where it asks for something else, "
        "change spec.json. Then say what you did with the settle command:": (
            list_open_notes(scope)
        ),
        "This was in the paste too, and it isn't saved anywhere:": rest,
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
