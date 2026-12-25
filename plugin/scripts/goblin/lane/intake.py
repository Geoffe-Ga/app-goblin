"""Build and merge only what the owner wrote, in the words they said yes to.

An issue on GitHub can be edited after the yes. The plan on the main branch can't,
without a change that the person sees. So each issue of the plan is written again from
there and compared.
"""

import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote as escape

from goblin.approvals.source import ApprovalError
from goblin.approvals.store import check
from goblin.epic.data import read_epics
from goblin.epic.filer import MARKED, Filer, without_marker
from goblin.epic.page import CHECKS
from goblin.epic.preview import covered
from goblin.github.client import Client, pick
from goblin.github.issues import read_issue
from goblin.github.repo import look_at_repo
from goblin.lane.clone import REMOTE, git, refuse_other_repo
from goblin.lane.rules import RefusedError
from goblin.scope.choices import read_scope
from goblin.spec.data import SpecError, read_spec
from goblin.state.github_state import read_work
from goblin.state.look import PLANNING_FOLDER
from goblin.state.resume import Backlog

NOT_THEIRS = "Nobody who owns this repo wrote #{}, whatever it says. Leave it alone."
NOT_IN_PLAN = (
    "#{} isn't in the plan that they said yes to. Show it to the person. If they want "
    "it built, put it in the plan and ask for a yes to that."
)
CHANGED = (
    "#{} doesn't say what they said yes to anymore. If the plan has changed since, "
    "with a new yes, file it again. Otherwise show the person what changed on GitHub, "
    "and ask which words hold."
)
NO_LIST = "The main branch has no plan."
NO_PLAN = "There's no yes to go by for #{}. {}"


def refuse_unapproved(
    client: Client, repo: str, clone: Path, issue: int, message: str | None
) -> None:
    """Stop unless an owner wrote the issue, and the yes covers what it says now.

    An issue outside every epic has no list to be on. That its owner wrote it is
    enough.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        clone: A clone of it. Only what it fetches from the main branch counts.
        issue: The number of the issue.
        message: The person's yes to the epic, which the caller read in chat.

    Raises:
        RefusedError: The issue isn't covered, and what to do.
        HelperError: GitHub failed.
    """
    found = read_issue(client, repo, issue)
    if not _is_by_an_owner(client, repo, found["user"] or {}):
        raise RefusedError(NOT_THEIRS.format(issue))
    lines = (found["body"] or "").splitlines()
    # Without its hidden line, an issue in an epic could pass for one outside of it.
    is_planned = any(map(MARKED.fullmatch, lines)) or _is_in_an_epic(
        client, repo, issue
    )
    if not is_planned:
        return
    refuse_other_repo(repo, clone)
    with tempfile.TemporaryDirectory() as folder:
        app = Path(folder) / "app"
        try:
            _copy_plan(client, repo, clone, app)
            check(app, "epic", message, covered(app))
            epics = read_epics(app)
            scope = read_scope(app, read_spec(app))
        except (ApprovalError, SpecError, OSError) as error:
            # Nobody else can find that folder, so leave its name out.
            why = str(error).replace(f"{app}/", "")
            raise RefusedError(NO_PLAN.format(issue, why)) from error
        planned = Filer(client, repo, app, scope).planned(epics, issue)
    if planned is None:
        raise RefusedError(NOT_IN_PLAN.format(issue))
    if planned != (found["title"], without_marker(found["body"])):
        raise RefusedError(CHANGED.format(issue))


def _is_by_an_owner(client: Client, repo: str, user: dict[str, Any]) -> bool:
    """Say whether a person with full rights wrote it, which the gate asks too."""
    if user.get("type") != "User":
        return False
    path = f"/repos/{repo}/collaborators/{escape(user['login'], safe='')}/permission"
    rights = pick(client.request("GET", path), "permission")
    return bool(rights["permission"] == "admin")


def _is_in_an_epic(client: Client, repo: str, issue: int) -> bool:
    """Say whether an open issue belongs to an epic."""
    backlog = Backlog(client, repo, read_work(client, repo))
    return any(epic and number == issue for epic, number in backlog.in_order())


def _copy_plan(client: Client, repo: str, clone: Path, app: Path) -> None:
    """Fill a new folder with the plan as the main branch has it on GitHub."""
    branch = look_at_repo(client, repo)["default_branch"]
    git(clone, "fetch", "--quiet", REMOTE, branch)
    wanted = (PLANNING_FOLDER, CHECKS)
    listed = git(clone, "ls-tree", "-r", "-z", "--name-only", "FETCH_HEAD", *wanted)
    names = [name for name in listed.split("\0") if name]
    if not {*names} - {CHECKS}:
        raise ApprovalError(NO_LIST)
    # An index of its own leaves alone what's staged in the clone.
    index = str(app.with_name("index"))
    git(clone, "read-tree", "FETCH_HEAD", GIT_INDEX_FILE=index)
    prefix = f"--prefix={app}/"
    git(clone, "checkout-index", prefix, "--", *names, GIT_INDEX_FILE=index)
