"""Keep how much a person wants explained: teach, brief or build.

    depth.py build --folder APP    when they say "Just build"

It counts from the next stop on, and next_idea.py goes by it.
Exit codes: 0 done, 1 it couldn't be kept, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.state.depth import Depth, describe, set_depth
from goblin.teaching.record import RecordError


def main(argv: list[str] | None = None) -> int:
    """Keep the depth, and say what the next stop looks like."""
    parser = argparse.ArgumentParser(
        description="Keep how much a person wants explained."
    )
    parser.add_argument("depth", choices=[depth.value for depth in Depth])
    parser.add_argument(
        "--folder", type=Path, required=True, help="the app's folder, or its clone"
    )
    options = parser.parse_args(argv)
    depth = Depth(options.depth)
    try:
        set_depth(options.folder, depth)
    except (RecordError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"From the next stop on. {describe(depth)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
