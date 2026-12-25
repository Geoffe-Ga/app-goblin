"""Check the samples before a person picks a look, and keep what they pick.

    suggest pick a starting point from what they said in the interview
    start   build a page of samples from a starting point for this kind of app
    brand   say what a logo or a site tells about a brand, and what to ask
    kit     start the brand's kit from its main color
    tokens  write the kit out as the style sheet that the app uses
    draw    draw the app's icons, its empty screens and a header from the kit
    look    check pictures before they're used, and how the pages show them
    raw     find colors that a reskin writes out where a token belongs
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

from goblin.design.artwork import check_picture, is_picture
from goblin.design.brand import Brand, BrandError, read_brand
from goblin.design.checks import find_problems
from goblin.design.drawings import ArtworkError, draw_all, write_all
from goblin.design.kit import (
    MADE,
    KitError,
    kit_file,
    make_kit,
    read_kit,
    write_kit,
    write_tokens,
)
from goblin.design.marks import check_marks
from goblin.design.page import HEX, PageError, read_page
from goblin.design.partners import WHITE, find_uses
from goblin.design.picks import PicksError, add_picks, check_whole, design_file
from goblin.design.raw import RawError, explain, read_change, read_issue
from goblin.design.starters import StarterError, build_page, kinds
from goblin.design.suggest import SuggestError, describe_fits, suggest
from goblin.safety.quote import quote
from goblin.safety.secrets import GitError
from goblin.state.look import PLANNING_FOLDER

PASSED = (
    "Every color pair and every control in the page's data passes, in every mix of "
    "the options.\n"
    "Not checked: words over a picture or see-through, and the page around the samples."
)
STARTED = (
    "Its samples pass the check as they are. Put the app's own words and today's look "
    "in, then check it again."
)
KIT_NEXT = (
    "Fill in the voice with the person: how it sounds, what it says and what it never "
    "says. Then write the tokens."
)
NO_FOLDER = "{} isn't there. Check the path, or make that folder first."
DRAWN = (
    "Keep them on the app's own address, or the icons won't show. Put the words in the "
    "app's language.\n"
    'If an icon has a word beside it, put aria-hidden="true" in place of its role and '
    'its label. If a picture only repeats the words next to it, use alt="".'
)
LOOKED = (
    "Everything passes.\n"
    "Not checked: whether the words for a screen reader are the right ones, and "
    "pictures that the styles put behind something."
)
WRONG_COLOR = "write the color like #1a2b3c"
ONLY_TOKENS = "Every color in it comes from the kit."
USE_TOKENS = (
    "A color that's written out stays behind when the kit changes. Use the token, or "
    "add the color to the kit first."
)
NOT_OURS = "{} holds something else. Pick another file for the tokens."
SHARED = "the files they shared"
FIX = "Fix each of these in the page, or leave that option out. Then check it again."


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(
        description="Check the samples of a look, and keep the one a person picks."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    pick = commands.add_parser("suggest", help="pick a starting point")
    pick.add_argument("--folder", type=Path, required=True, help="the app's folder")
    pick.set_defaults(run=suggest_start)
    start = commands.add_parser("start", help="build a page from a starting point")
    start.add_argument("kind", help=f"one of: {', '.join(kinds())}")
    start.add_argument("--app", required=True, help="the app's name")
    start.add_argument(
        "--page", type=Path, required=True, help="the HTML file to write, a new one"
    )
    start.add_argument("--kit", type=Path, help="the brand's kit, to offer it first")
    start.set_defaults(run=start_page)
    brand = commands.add_parser("brand", help="read a brand from a logo or a site")
    brand.add_argument(
        "files", type=Path, nargs="+", help="a logo as SVG or PNG, or HTML and CSS"
    )
    brand.set_defaults(run=show_brand)
    kit = commands.add_parser("kit", help="start a kit from the brand's main color")
    kit.add_argument("--folder", type=Path, required=True, help="the app's folder")
    kit.add_argument("--brand", required=True, help="the main color, like #1a2b3c")
    kit.add_argument("--accent", default="", help="a second color")
    kit.add_argument("--headings", default="", help="the font for headings")
    kit.add_argument("--words", default="", help="the font for everything else")
    kit.set_defaults(run=start_kit)
    tokens = commands.add_parser("tokens", help="write the kit as a style sheet")
    tokens.add_argument("--folder", type=Path, required=True, help="the app's folder")
    tokens.add_argument("--css", type=Path, required=True, help="the file to write")
    tokens.set_defaults(run=save_tokens)
    draw = commands.add_parser("draw", help="draw the app's own pictures")
    draw.add_argument("--folder", type=Path, required=True, help="the app's folder")
    draw.add_argument("--app", required=True, help="the app's name")
    draw.add_argument(
        "--to", type=Path, required=True, help="the folder for the pictures"
    )
    draw.set_defaults(run=draw_pictures)
    look = commands.add_parser("look", help="check pictures before they're used")
    look.add_argument(
        "files", type=Path, nargs="+", help="pictures, and pages that show them"
    )
    look.add_argument("--words", type=color, help="the color of words on the pictures")
    look.add_argument("--words-in-dark", type=color, help="their color in dark mode")
    look.set_defaults(run=look_at_pictures)
    raw = commands.add_parser("raw", help="find colors that should be tokens")
    raw.add_argument("--folder", type=Path, required=True, help="the app's folder")
    what = raw.add_mutually_exclusive_group()
    what.add_argument(
        "--base", default="origin/main", help="check what this branch adds to it"
    )
    what.add_argument("--issue", type=Path, help="check the text of an issue instead")
    raw.set_defaults(run=find_raw_colors)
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


def color(text: str) -> str:
    """Accept a color that can be measured."""
    if not HEX.fullmatch(text):
        raise argparse.ArgumentTypeError(WRONG_COLOR)
    return text


def suggest_start(options: argparse.Namespace) -> int:
    """Name the starting point that fits their answers, and two others."""
    idea = options.folder / PLANNING_FOLDER / "IDEA.md"
    fits = suggest(idea.read_text(encoding="utf-8"))
    print(*describe_fits(fits), sep="\n")
    return 0


def start_page(options: argparse.Namespace) -> int:
    """Write a page of samples, and never over a page that's already there."""
    kit = read_kit(options.kit) if options.kit else None
    page = build_page(options.kind, options.app, kit=kit)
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


def start_kit(options: argparse.Namespace) -> int:
    """Write a new kit, and never over one that a person may have changed."""
    kit = make_kit(
        options.brand,
        options.accent,
        headings=options.headings,
        words=options.words,
    )
    path = kit_file(options.folder)
    need_folder(path)
    with path.open("x", encoding="utf-8") as file:
        file.write(write_kit(kit))
    print(f"Wrote {path}", KIT_NEXT, sep="\n")
    return 0


def need_folder(path: Path) -> None:
    """Say in plain words that the folder of a new file is missing."""
    if not path.parent.is_dir():
        raise KitError(NO_FOLDER.format(path.parent))


def save_tokens(options: argparse.Namespace) -> int:
    """Write the kit's style sheet, over an older one of its own only."""
    sheet = write_tokens(read_kit(kit_file(options.folder)))
    if options.css.exists() and not options.css.read_text("utf-8").startswith(MADE):
        raise KitError(NOT_OURS.format(options.css))
    need_folder(options.css)
    options.css.write_text(sheet, encoding="utf-8")
    print(f"Wrote {options.css}")
    return 0


def draw_pictures(options: argparse.Namespace) -> int:
    """Draw every picture, and say how a page uses each."""
    drawings = draw_all(read_kit(kit_file(options.folder)), options.app)
    for path, drawing in zip(write_all(drawings, options.to), drawings, strict=True):
        print(f"Wrote {path}", drawing.use, "", sep="\n")
    print(DRAWN)
    return 0


def look_at_pictures(options: argparse.Namespace) -> int:
    """Name what's wrong with each picture, and with how each page shows one."""
    problems = [
        problem
        for path in options.files
        for problem in (
            check_picture(path, options.words, options.words_in_dark)
            if is_picture(path)
            else check_marks(path)
        )
    ]
    if problems:
        print(*problems, sep="\n", file=sys.stderr)
        return 1
    print(LOOKED)
    return 0


def find_raw_colors(options: argparse.Namespace) -> int:
    """Name each color that a reskin writes out, and the token to use."""
    kit = read_kit(kit_file(options.folder))
    found = (
        read_issue(options.issue.read_text(encoding="utf-8"))
        if options.issue
        else read_change(options.folder, options.base)
    )
    if problems := [explain(raw, kit) for raw in found]:
        print(*problems, USE_TOKENS, sep="\n", file=sys.stderr)
        return 1
    print(ONLY_TOKENS)
    return 0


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
        ArtworkError,
        BrandError,
        GitError,
        KitError,
        PageError,
        PicksError,
        RawError,
        StarterError,
        SuggestError,
        OSError,
        UnicodeDecodeError,
    ) as error:
        print(error, file=sys.stderr)
        return 1
    return code


if __name__ == "__main__":
    sys.exit(main())
