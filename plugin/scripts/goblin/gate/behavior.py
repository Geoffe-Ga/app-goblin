"""Find a changed test of what a rescued app does today.

A clean-up may add such a test. One that has to change a test did more than clean up,
or the test watched the wrong thing, and only the person can say which.
"""

import json
from pathlib import Path

from goblin.gate.change import ChangedFile
from goblin.gate.check_settings import CHANGED_IN_PLACE, find_start, read_both
from goblin.gate.parts import PullRequest
from goblin.github.client import Client
from goblin.rescue.refactor.kept import SCRIPT, VISITS, compare_visits
from goblin.rescue.repair import replay

ADDED = "added"


def changed_behavior(
    client: Client, pull: PullRequest, files: list[ChangedFile]
) -> list[str]:
    """Return each file of those tests that lost or changed one.

    A new file has nothing to compare it with, and can't take a test away. A file
    that's gone or moved can.

    Raises:
        GitHubError: GitHub couldn't show a file.
    """
    old = [
        file
        for file in files
        if {VISITS, SCRIPT} & {*file.names} and file.status != ADDED
    ]
    return [file.names[0] for file in old if _is_touched(client, pull, file)]


def _is_touched(client: Client, pull: PullRequest, file: ChangedFile) -> bool:
    """Say whether a file has a test less than before, or a different one."""
    if file.status != CHANGED_IN_PLACE:
        return True
    name = file.names[0]
    before, after = read_both(client, pull, name, find_start(client, pull))
    if name == SCRIPT:
        # A newer App Goblin brings a newer script for the visits.
        return after != Path(replay.__file__).read_bytes()
    try:
        return any(compare_visits(json.loads(before), json.loads(after)))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return True
