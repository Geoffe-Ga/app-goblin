"""Open an app to real people, after the person tried it and said yes.

First comes a page that says what a yes means: who can open the app, what it
keeps and whether that can be brought back. The page is only written when nothing
is missing. The yes covers that page, and only then the test mark goes.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from goblin.approvals.store import check
from goblin.deploy.budget import BudgetError, read
from goblin.deploy.first_look import find_problems
from goblin.deploy.record import read_live
from goblin.deploy.shared import find_in_package
from goblin.deploy.site import Ask
from goblin.state.look import PLANNING_FOLDER

STEP = "launch"
# The person reads this one before the yes. LAUNCH.md, after it, says that the app
# is launched.
PAGE = "LAUNCH_CHECK.md"
DONE = "LAUNCH.md"
STAGE, LAUNCHED = "stage.py", "launched.txt"
OLDEST_BACKUP = timedelta(days=7)
BACKUP = "- **Backup:** "
PRIVACY = "- **Privacy page:** "

NOT_READY = "Not ready to launch."
NO_ADDRESS = 'The app isn\'t live yet. Put it online first, with "deploy.py live".'
NO_BACKUP = (
    "There's no tested backup, and the app keeps things that people would miss. "
    'Deploy it with the backup in place, then keep the proof with "backup".'
)
OLD_BACKUP = (
    "The newest tested backup is from {}, and that's more than a week ago. Deploy "
    'once more, then keep the new proof with "backup".'
)
NO_PRIVACY_PAGE = (
    "The app keeps things about people, so it needs a page that tells them what, why "
    "and how to have it removed. Build one, then name its path with --privacy-page."
)


class LaunchError(Exception):
    """The app can't open to real people yet. The message says why."""


@dataclass(frozen=True)
class Facts:
    """What the goblin knows about the app that no script can see."""

    main_job: str
    who: str
    about_people: tuple[str, ...] = ()
    other: tuple[str, ...] = ()
    privacy_page: str | None = None

    @property
    def keeps_something(self) -> bool:
        """Say whether anything would be lost with the database."""
        return bool(self.about_people or self.other)


def find_missing(app: Path, facts: Facts, ask: Ask | None, now: datetime) -> list[str]:
    """Name everything that has to be there before the person is asked.

    Raises:
        RecordError: What's known about the live app is damaged.
        OSError: A file can't be read.
    """
    live = [*find_problems(ask)] if ask else [NO_ADDRESS]
    return [
        *live,
        *_check_backup(read_live(app).get("backup"), facts, now),
        *_check_privacy(facts, ask),
        *_check_budget(app),
    ]


def write_page(app: Path, facts: Facts, now: datetime) -> Path:
    """Write what a yes would mean, for the person to read."""
    live = read_live(app)
    lines = [
        "# Before the launch",
        "",
        f"The app: {live['address']}",
        "",
        "## Try it first",
        "",
        "Open the app on your phone and do its main job yourself, from start to "
        f"finish: {facts.main_job}",
        "",
        "## What your yes means",
        "",
        f"- **Who can open it:** {facts.who}",
        *_say_what_it_keeps(facts),
        *_say_how_it_comes_back(live.get("backup"), facts),
        *(f"- **The bill:** {each}" for each in read(app).describe()),
        "- **What changes:** the test mark goes, sign-ups open and search engines may "
        "list the app.",
        "",
        f"Checked on {now:%Y-%m-%d}.",
    ]
    path = app / PLANNING_FOLDER / PAGE
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def launch(app: Path, message: str, ask: Ask | None, now: datetime) -> list[str]:
    """Take the test mark away, once the person's yes covers the page.

    What the page says is looked at once more, because days can go by before a yes.

    Returns:
        The files that were written.

    Raises:
        ApprovalError: There's no yes to this page.
        LaunchError: The page isn't true anymore, or no file marks the app.
        RecordError: What's known about the live app is damaged.
        OSError: A file can't be read or written.
    """
    check(app, STEP, message, [PAGE])
    if missing := find_missing(app, _read_facts(app), ask, now):
        raise LaunchError("\n- ".join([NOT_READY, *missing]))
    found = [
        path
        for path in find_in_package(app, STAGE)
        if (path.parent / "online.py").exists()
    ]
    if len(found) != 1:
        raise LaunchError(f"There should be one {STAGE} beside an online.py in {app}.")
    address, day = read_live(app)["address"], f"{now:%Y-%m-%d}"
    done = app / PLANNING_FOLDER / DONE
    files = {
        found[0].with_name(LAUNCHED): (
            f"Launched on {day}, after the owner's yes. Without this file, the app is "
            "a test version again.\n"
        ),
        done: (
            f"# Launched\n\n{address} is open to real people since {day}. "
            f"[What the owner said yes to]({PAGE}).\n"
        ),
    }
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    return [str(path.relative_to(app)) for path in files]


def _read_facts(app: Path) -> Facts:
    """Return what has to hold still, from the page that the person said yes to."""
    page = (app / PLANNING_FOLDER / PAGE).read_text(encoding="utf-8")
    privacy = re.search(rf"^{re.escape(PRIVACY)}(/\S*) ", page, re.MULTILINE)
    return Facts(
        main_job="",
        who="",
        # Only an app that keeps something has a line about its backup.
        other=("what the page lists",) if f"\n{BACKUP}" in page else (),
        privacy_page=privacy[1] if privacy else None,
    )


def _check_backup(proof: Any, facts: Facts, now: datetime) -> Iterator[str]:
    """Say what's wrong with the backup, if the app needs one."""
    if not facts.keeps_something:
        return
    try:
        made = datetime.strptime(proof["at"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)
    except (KeyError, TypeError, ValueError):
        yield NO_BACKUP
        return
    if now - made > OLDEST_BACKUP:
        yield OLD_BACKUP.format(f"{made:%Y-%m-%d}")


def _check_privacy(facts: Facts, ask: Ask | None) -> Iterator[str]:
    """Say what's wrong with the privacy page, if the app needs one."""
    if facts.privacy_page is None:
        if facts.about_people:
            yield NO_PRIVACY_PAGE
    elif ask and not (page := ask("GET", facts.privacy_page)).went_well:
        yield f"The privacy page {facts.privacy_page} {page}."


def _check_budget(app: Path) -> Iterator[str]:
    """Say whether the person still has to answer about the bill."""
    try:
        read(app)
    except BudgetError as error:
        yield str(error)


def _say_what_it_keeps(facts: Facts) -> Iterator[str]:
    """List what the app stores, and what that calls for."""
    if facts.about_people:
        yield f"- **What it keeps about people:** {', '.join(facts.about_people)}"
    if facts.other:
        yield f"- **What else it keeps:** {', '.join(facts.other)}"
    if not facts.keeps_something:
        yield "- **What it keeps:** nothing"
    if facts.privacy_page:
        yield f"{PRIVACY}{facts.privacy_page} tells people about it."
    else:
        yield f"{PRIVACY}none, because the app keeps nothing about people."


def _say_how_it_comes_back(proof: Any, facts: Facts) -> Iterator[str]:
    """Say whether the backup works."""
    if facts.keeps_something:
        yield (
            f"{BACKUP}the log of a deploy says that one from {proof['at']} was "
            f"restored and compared, and all {proof['rows']} rows matched."
        )
