"""Turn the ranking into small issues, the worst first, for one yes.

Each issue takes one function a step closer to what's easy to follow, and names the
visits that would notice a mistake. When no visit would, an issue that adds a test
comes first. The issues are filed and built the way every epic is.
"""

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from goblin.approvals.store import has_yes
from goblin.epic.data import Epic, epic_path, read_epics
from goblin.rescue.files import App
from goblin.rescue.refactor.guards import Spot, find_guards
from goblin.rescue.refactor.issues import NEW_TOOL, Step, write_step, write_test
from goblin.rescue.refactor.measure import EASY
from goblin.rescue.refactor.ranking import Ranking
from goblin.rescue.refactor.uses import SCRIPTS
from goblin.scope.choices import Scope, read_scope
from goblin.spec.data import Spec, SpecError, read_spec, spec_path

STEP = "refactor"
# More than this is too long a list for one yes, and too long to wait for the end.
MOST = 20
# A small step is one that a person can still check. A huge function gets bigger ones.
SMALL_STEP, MOST_STEPS = 10, 4
TITLE = "The clean-up"
OUTCOME = (
    "The app does exactly what it did before, and its code is easy to follow and to "
    "change."
)
NOTHING = f"Nothing is over {EASY}, so there's nothing to plan."


@dataclass
class Plan:
    """The issues to agree to, and how many functions have to wait for later ones."""

    issues: list[dict[str, Any]]
    waiting: int


# The tools that run a website's own tests. Adding the first one adds packages.
TEST_TOOLS = re.compile(
    r"\"(?:vitest|jest|mocha|ava|jasmine|cypress|@playwright/test)\"\s*:"
)


@dataclass
class Planner:
    """Writes the issues one after the other, each with the next number."""

    epic: str
    app: App
    guards: dict[Spot, list[str]]
    issues: list[dict[str, Any]] = field(default_factory=list)
    # The issue that brings the first test tool. The later tests wait for it.
    brings_tool: str = ""

    def add(self, spot: Spot) -> None:
        """Add every issue for one function."""
        after = [] if self.guards[spot] else [self._add_test(spot)]
        targets = list_targets(spot.function.ways)
        for number, target in enumerate(targets, 1):
            step = Step(spot, target, number, len(targets))
            text = self.app.texts[spot.path]
            issue = write_step(self._next(), step, self.guards[spot], text)
            self.issues.append(issue | {"after": after})
            after = [issue["id"]]

    def _add_test(self, spot: Spot) -> str:
        """Add the issue that has a function watched, and return its ID."""
        issue = write_test(self._next(), spot)
        self.issues.append(issue)
        if PurePosixPath(spot.path).suffix in SCRIPTS and not self._has_tool():
            if self.brings_tool:
                issue["after"] = [self.brings_tool]
            else:
                issue["risks"] = [NEW_TOOL]
                self.brings_tool = issue["id"]
        return str(issue["id"])

    def _has_tool(self) -> bool:
        """Say whether the app can run tests of its pages already."""
        return any(
            TEST_TOOLS.search(text)
            for path, text in self.app.texts.items()
            if PurePosixPath(path).name == "package.json"
        )

    def _next(self) -> str:
        """Return the ID for one more issue."""
        return f"{self.epic}.{len(self.issues) + 1}"


def make_plan(folder: Path, app: App, ranking: Ranking, epic: str) -> Plan:
    """Return the issues that untangle an app, the worst function first.

    Args:
        folder: The app's code, with the visits that were written down.
        app: What was read of it.
        ranking: Its tangled files, in order.
        epic: The ID of the epic that the issues go in.

    Raises:
        SpecError: There's nothing to untangle.
        BehaviorError: Nobody can tell what a clean-up would break.
        CopyError: A copy of the app didn't start.
        OSError: A file can't be read or written.
    """
    spots = [
        Spot(file.path, each) for file in ranking.tangles for each in file.functions
    ]
    if not spots:
        raise SpecError(NOTHING)
    chosen = list(_choose(spots))
    planner = Planner(epic, app, find_guards(folder, chosen))
    for spot in chosen:
        planner.add(spot)
    return Plan(planner.issues, len(spots) - len(chosen))


def list_targets(ways: int) -> list[int]:
    """Return how many ways may be left after each step, down to what's easy."""
    over = ways - EASY
    steps = min(MOST_STEPS, -(-over // SMALL_STEP))
    return [ways - over * number // steps for number in range(1, steps + 1)]


def _choose(spots: Iterable[Spot]) -> Iterator[Spot]:
    """Yield the functions that fit on one list, the worst first."""
    room = MOST
    for spot in spots:
        # One more, in case it needs a test first.
        room -= len(list_targets(spot.function.ways)) + 1
        if room < 0:
            return
        yield spot


def next_epic(folder: Path) -> tuple[list[dict[str, Any]], str]:
    """Return the epics that stay in the app's plan, and the ID for a new one.

    A clean-up that nobody said yes to makes room for the new one.

    Raises:
        SpecError: The plan that's there isn't whole.
        ApprovalError: The file that keeps each yes is damaged.
        OSError: A file can't be read.
    """
    path = epic_path(folder)
    if not path.is_file():
        return [], "E1"
    newest = read_epics(folder)[-1]
    held = json.loads(path.read_bytes())["epics"]
    if _is_refactor(newest) and not has_yes(folder, STEP):
        held.pop()
    last = max((int(epic["id"][1:]) for epic in held), default=0)
    return held, f"E{last + 1}"


def _is_refactor(epic: Epic) -> bool:
    """Say whether an epic only cleans up."""
    return all(issue.is_refactor for issue in epic.issues)


def save_epic(
    folder: Path, before: list[dict[str, Any]], name: str, plan: Plan
) -> None:
    """Put the clean-up at the end of the app's plan.

    Raises:
        OSError: The file can't be written.
    """
    epic = {
        "id": name,
        "title": "Untangle the code",
        "outcome": OUTCOME,
        "issues": plan.issues,
    }
    path = epic_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    held = json.dumps({"epics": [*before, epic]}, indent=2, ensure_ascii=False)
    path.write_text(f"{held}\n", encoding="utf-8")


def find_scope(folder: Path) -> Scope:
    """Return what the person chose for the app, if they chose anything yet.

    A rescued app has no spec before it joins the main path, and a clean-up adds
    nothing that would need one.

    Raises:
        SpecError: The spec or the scope isn't whole.
        OSError: A file can't be read.
    """
    if spec_path(folder).exists():
        return read_scope(folder, read_spec(folder))
    return Scope(Spec(TITLE, OUTCOME, (), {}, ()), ())
