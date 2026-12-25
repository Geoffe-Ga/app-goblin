"""Say how to write a stop, and pick the one idea to explain there.

    next_idea.py STOP --folder APP

A stop is a step that waits for a yes, by the same names as in approvals.py. Each
idea is remembered, so it comes up once. The same stop twice in a row is one
stop, because a correction brings it up again.
Exit codes: 0 done, 1 the record can't be used, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.approvals.store import COVERS
from goblin.state.depth import FORMS, Depth, describe, read_depth
from goblin.teaching.ideas import find_new, read_ideas
from goblin.teaching.record import RecordError, Taught, add_taught, read_taught

OFFER = (
    'Tell them once that "Brief me" and "Just build" make every stop shorter, and '
    '"Teach me" brings the explanations back.'
)
NOTHING = "No new idea for this stop. Go on without one."


def write_stop(app: Path, stop: str) -> str:
    """Say how to write this stop, and give the idea to explain if there's one.

    Raises:
        RecordError: The app has no planning folder, or the record is damaged.
        OSError: A file can't be read or written.
    """
    chosen, taught = read_depth(app), read_taught(app)
    depth = chosen or Depth.TEACH
    parts = [describe(depth)]
    if not (chosen or taught):
        parts.append(OFFER)
    parts.append(_next_idea(app, stop, taught, FORMS[depth].idea) or NOTHING)
    return "\n\n".join(parts)


def _next_idea(app: Path, stop: str, taught: list[Taught], how: str) -> str | None:
    """Return the idea for this stop and how to explain it, and remember it."""
    had_one_here = bool(taught) and taught[-1].stop == stop
    idea = find_new(read_ideas(stop), {each.idea for each in taught})
    if not how or had_one_here or idea is None:
        return None
    add_taught(app, Taught(stop, idea.title))
    return f"# {idea.title}\n\n{idea.words}\n\n{how}"


def main(argv: list[str] | None = None) -> int:
    """Print how to write one stop."""
    parser = argparse.ArgumentParser(
        description="Say how to write a stop, and pick the idea to explain."
    )
    parser.add_argument("stop", choices=COVERS, help="the step that waits for a yes")
    parser.add_argument(
        "--folder", type=Path, required=True, help="the app's folder, or its clone"
    )
    options = parser.parse_args(argv)
    try:
        print(write_stop(options.folder, options.stop))
    except (RecordError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
