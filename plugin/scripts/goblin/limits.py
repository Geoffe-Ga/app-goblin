"""Every limit on what a build may use, in one place.

Change a number here and nowhere else. The scripts read it when they run, and the
workflows that App Goblin writes into an app are filled in with it. In an app that has
such a workflow already, the old number stays until the file is written again.

sgsg writes the time limit for the app's own checks, and the reviewer's is in
plugin/templates/review.
"""

import re

# How often an issue may fail its checks or its review before it's put aside.
TRIES = 3
# How many issues are built at the same time. Work that was put aside doesn't count.
# Leave it at 1 for now: lane.py's "step" follows the oldest pull request and no other.
LANES = 1
# How long GitHub lets one run go on, in minutes, before it stops it.
CHECK_MINUTES = 15
PACKAGE_SCAN_MINUTES = 5
CLAUDE_SCAN_MINUTES = 20

BLANK = re.compile(r"__([A-Z_]+_MINUTES)__")


def fill_limits(workflow: str) -> str:
    """Put the time limits in a workflow's text, wherever it names one."""
    return BLANK.sub(lambda found: str(globals()[found[1]]), workflow)
