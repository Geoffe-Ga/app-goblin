"""Pick the one idea to explain at a stop, and remember that they've had it.

    next_idea.py STOP --folder APP

A stop is a step that waits for a yes, by the same names as in approvals.py. The
same stop twice in a row is one stop, because a correction brings it up again.
Exit codes: 0 done, 1 the record can't be used, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.approvals.store import COVERS
from goblin.teaching.ideas import find_new, read_ideas
from goblin.teaching.record import RecordError, Taught, add_taught, read_taught

NOTHING = "No new idea for this stop. Go on without one."


def next_idea(app: Path, stop: str) -> str:
    """Return the idea to explain at this stop, or why there's none.

    Raises:
        RecordError: The app has no planning folder, or the record is damaged.
        OSError: A file can't be read or written.
    """
    taught = read_taught(app)
    had_one_here = bool(taught) and taught[-1].stop == stop
    idea = find_new(read_ideas(stop), {each.idea for each in taught})
    if had_one_here or idea is None:
        return NOTHING
    add_taught(app, Taught(stop, idea.title))
    return (
        f"# {idea.title}\n\n{idea.words}\n\n"
        "Explain it in two or three sentences of your own, with their app in them."
    )


def main(argv: list[str] | None = None) -> int:
    """Print the idea for one stop."""
    parser = argparse.ArgumentParser(
        description="Pick the one idea to explain at a stop."
    )
    parser.add_argument("stop", choices=COVERS, help="the step that waits for a yes")
    parser.add_argument(
        "--folder", type=Path, required=True, help="the app's folder, or its clone"
    )
    options = parser.parse_args(argv)
    try:
        print(next_idea(options.folder, options.stop))
    except (RecordError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
