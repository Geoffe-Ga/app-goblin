"""Put every part of a half-built app on one page, and change nothing in it.

    rescue_map.py --app FOLDER              print the page
    rescue_map.py --app FOLDER --save FILE  keep it outside the app too

It reads the code and its history. Keys are named and never shown. Exit codes:
0 done, 1 the app can't be read or the page can't be kept, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.rescue.files import read_app
from goblin.rescue.page import write_page
from goblin.rescue.parts import draw_map

INSIDE = "Keep the map outside the app's folder, so nothing in the app changes."


def build_parser() -> argparse.ArgumentParser:
    """Describe the command."""
    parser = argparse.ArgumentParser(
        description="Put every part of a half-built app on one page. Changes nothing."
    )
    parser.add_argument("--app", type=Path, required=True, help="the app's folder")
    parser.add_argument(
        "--save", type=Path, help="a file outside the app to keep it in"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Print the map, or say what couldn't be read."""
    options = build_parser().parse_args(argv)
    if options.save and options.save.resolve().is_relative_to(options.app.resolve()):
        print(INSIDE, file=sys.stderr)
        return 1
    try:
        page = write_page(draw_map(read_app(options.app)))
        if options.save:
            options.save.parent.mkdir(parents=True, exist_ok=True)
            options.save.write_text(page, encoding="utf-8")
    except OSError as error:
        print(f"{error.filename}: {error.strerror}.", file=sys.stderr)
        return 1
    print(page, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
