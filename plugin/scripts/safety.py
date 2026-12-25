"""Check what comes in from outside, and what's about to go out."""

import argparse
import sys

from goblin.safety.quote import quote


def run_quote(arguments: argparse.Namespace) -> int:
    """Quote standard input, whatever it holds."""
    text = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    print(quote(text, arguments.source).text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(prog="safety.py", description=__doc__)
    quoting = parser.add_subparsers(required=True).add_parser(
        "quote", help="mark words from outside as information, read from standard input"
    )
    quoting.add_argument(
        "--from",
        dest="source",
        required=True,
        metavar="SOURCE",
        help='where the words came from, like "issue 12"',
    )
    quoting.set_defaults(run=run_quote)
    return parser


def main(arguments: list[str] | None = None) -> int:
    """Run one command and return its exit code."""
    parsed = build_parser().parse_args(arguments)
    code: int = parsed.run(parsed)
    return code


if __name__ == "__main__":
    sys.exit(main())
