"""Check the samples before a person picks a look, and keep what they pick.

    start   build a page of samples from a starting point for this kind of app
    brand   say what a logo or a site tells about a brand, and what to ask
    check   measure every sample on a design page, before anyone sees it
    save    add the picks they pasted to docs/goblin/DESIGN.md, word for word

The picks come from a file and not from the command line, so no shell can
change them. It only ever adds to the end. The newest picks count.

Exit codes: 0 done, 1 not done or not ready to show, and why, 2 wrong command.
"""

import argparse
import sys
from collections.abc import Iterator
from datetime import date
from pathlib import Path

from goblin.design.brand import Brand, BrandError, read_brand
from goblin.design.checks import find_problems
from goblin.design.page import PageError, read_page
from goblin.design.partners import WHITE, find_uses
from goblin.design.picks import PicksError, add_picks, check_whole, design_file
from goblin.design.starters import StarterError, build_page, kinds
from goblin.safety.quote import quote

PASSED = (
    "Every color pair and every control in the page's data passes, in every mix of "
    "the options.\n"
    "Not checked: words over a picture or see-through, and the page around the samples."
)
STARTED = (
    "Its samples pass the check as they are. Put the app's own words and today's look "
    "in, then check it again."
)
SHARED = "the files they shared"
FIX = "Fix each of these in the page, or leave that option out. Then check it again."


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(
        description="Check the samples of a look, and keep the one a person picks."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start", help="build a page from a starting point")
    start.add_argument("kind", help=f"one of: {', '.join(kinds())}")
    start.add_argument("--app", required=True, help="the app's name")
    start.add_argument(
        "--page", type=Path, required=True, help="the HTML file to write, a new one"
    )
    start.set_defaults(run=start_page)
    brand = commands.add_parser("brand", help="read a brand from a logo or a site")
    brand.add_argument(
        "files", type=Path, nargs="+", help="a logo as SVG or PNG, or HTML and CSS"
    )
    brand.set_defaults(run=show_brand)
    check = commands.add_parser("check", help="measure every sample on a page")
    check.add_argument("page", type=Path, help="the page, as an HTML file")
    check.set_defaults(run=check_samples)
    save = commands.add_parser("save", help="add the picks they pasted to DESIGN.md")
    save.set_defaults(run=save_picks)
    save.add_argument("--folder", type=Path, required=True, help="the app's folder")
    save.add_argument(
        "--picks", type=Path, required=True, help="a file with exactly what they pasted"
    )
    save.add_argument(
        "--date",
        type=date.fromisoformat,
        required=True,
        help="the day they picked, like 2026-12-24",
    )
    return parser


def start_page(options: argparse.Namespace) -> int:
    """Write a page of samples, and never over a page that's already there."""
    page = build_page(options.kind, options.app)
    with options.page.open("x", encoding="utf-8") as file:
        file.write(page)
    print(f"Wrote {options.page}", STARTED, sep="\n")
    return 0


def show_brand(options: argparse.Namespace) -> int:
    """Say what the files hold, then what to ask the person."""
    print(*describe_brand(read_brand(options.files)), sep="\n")
    return 0


def describe_brand(brand: Brand) -> Iterator[str]:
    """Write a brand out, with what each color can be used for."""
    yield "# Colors, the most used first"
    for color in brand.colors:
        uses = find_uses(color, WHITE)
        yield f"- {color} for shapes, and for buttons with {uses.on} words on them."
        for what, best in (("words", uses.words), ("thin lines and icons", uses.edges)):
            yield (
                f"  On white it also works for {what}."
                if best == color
                else f"  On white it's too pale for {what}. Use {best} for those."
            )
    yield f"Black, white and grays: {', '.join(brand.grays) or 'none'}"
    yield "\n# Letters"
    fonts = [f"Headings: {name}" for name in brand.headings]
    fonts += [f"The rest: {name}" for name in brand.letters]
    yield quote("\n".join(fonts), SHARED).text
    yield "\n# How it sounds"
    yield quote("\n".join(brand.sentences[:5]), SHARED).text
    yield "\n# Ask the person"
    yield from (f"{place}. {it}" for place, it in enumerate(brand.questions, 1))


def check_samples(options: argparse.Namespace) -> int:
    """Name every sample that can't be read or pressed."""
    problems = find_problems(read_page(options.page.read_text(encoding="utf-8")))
    if problems:
        print(*problems, FIX, sep="\n", file=sys.stderr)
        return 1
    print(PASSED)
    return 0


def save_picks(options: argparse.Namespace) -> int:
    """Add the picks to the app's design file."""
    path = design_file(options.folder)
    block = options.picks.read_bytes()
    check_whole(block)
    added = add_picks(path, block, options.date)
    print(f"Added to {path}" if added else f"{path} already ends with these picks.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why it can't be done."""
    options = build_parser().parse_args(argv)
    try:
        code: int = options.run(options)
    except (
        BrandError,
        PageError,
        PicksError,
        StarterError,
        OSError,
        UnicodeDecodeError,
    ) as error:
        print(error, file=sys.stderr)
        return 1
    return code


if __name__ == "__main__":
    sys.exit(main())
