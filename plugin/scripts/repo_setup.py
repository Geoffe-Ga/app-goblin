"""Set up an app's repo: the starter app, its checks, the plan and the lock.

    choose --folder APP --repo OWNER/NAME ...  write SETUP.md, which their yes covers
    starter --folder APP --to CLONE ...        add the starter app to an empty repo
    next --repo OWNER/NAME                     name the one step that comes next
    protect --repo OWNER/NAME                  lock the main branch

APP is the folder where the app's planning files wait. Every step is proven from
GitHub, so this can stop anywhere, and it carries on at the right step. No file
that's already there is replaced.

Exit codes: 0 done, 1 it wasn't done, and why, 2 wrong command, 3 repo out of reach.
"""

import argparse
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import reviewer_status
from goblin.gate.protection import look_at_protection
from goblin.github.checks import FAILED, PASSED, read_checks
from goblin.github.client import API, Client, HelperError, pick
from goblin.github.repo import look_at_repo, repo_name
from goblin.setup.choices import (
    LICENSES,
    PAGE,
    READERS,
    Choices,
    SetupError,
    read_parts,
    save_page,
)
from goblin.setup.lock import lock
from goblin.setup.starter import Yeses, add_starter, make_starter
from goblin.state.look import PLANNING_FOLDER, files_on_github, look_in_folder
from reviewer_status import SECOND_REVIEWS
from setup_status import (
    Place,
    Result,
    check_first_pull,
    check_review_token,
    find_open_pull,
)

Check = Callable[[], Result]

NOT_A_PLAN = "{} holds no plan with a SCOPE.md, so there's nothing to go by."
NO_KEY = "No GitHub key. Set GH_TOKEN first."
STARTER_FILES = frozenset({".github/workflows/ci.yml", "scripts/check-all.sh"})
PLAN_FILES = frozenset(
    {f"{PLANNING_FOLDER}/{name}" for name in ("SPEC.md", "SETUP.md")}
)

NO_STARTER = Result(
    why="The main branch doesn't hold the starter app yet.",
    next="Get the setup yes, then run repo_setup.py starter and push what it makes.",
)
IN_A_PULL = (
    "Check whether it brings an app and its checks. If it does, it's the first pull "
    "request: don't run the starter, get its checks green, give the person the summary "
    "and let them press Merge. If it doesn't, finish it first, then add the starter."
)
NOT_STARTED = Result(
    why="No check has run on the main branch yet.",
    next="Look again in a minute. If nothing starts, ask the person to open the "
    "repo's Actions tab and turn workflows on.",
)
RUNNING = Result(
    why="The checks on the main branch are still running.",
    next="Wait for them. Don't open a pull request before they pass.",
)
NO_PULL = Result(
    why="The plan isn't on the main branch yet, and no pull request brings it.",
    next="Open the first pull request, with the plan and Claude's reviewer.",
)
NO_PLAN = Result(
    why="{} The plan isn't on the main branch, so nothing says what to build.",
    next="Write no more code yet. Open a pull request with the plan and Claude's "
    "reviewer. If the plan has to stay out of this repo, run this again with "
    "--plan-stays and the folder that holds it.",
)
TWO_REVIEWS = Result(
    why="Another Claude review is on the main branch: {}. It can take its rules from "
    "the pull request that it judges, and two reviews use up their plan twice as fast.",
    next="Take it out in a small pull request. It changes workflows, so the person "
    "merges it.",
)
LOCK_IT = "Run repo_setup.py protect."
FINISHED = "Setup is finished. Plan the epic with the file-epic skill."


def run_choose(options: argparse.Namespace, _api: str) -> str:
    """Write the page, and say what to do with it."""
    choices = Choices(
        repo=options.repo,
        readers=options.readers,
        parts=read_parts(options.parts),
        license=options.license,
        holder=options.holder,
    )
    page = save_page(options.folder, choices)
    return (
        f"Wrote {page}. Run approvals.py ask setup with --file {PAGE}, show them the "
        "whole page, and wait for a yes."
    )


def run_starter(options: argparse.Namespace, _api: str) -> str:
    """Add the starter, and say what to do with it."""
    yeses = Yeses(options.scope_yes, options.setup_yes)
    written = add_starter(options.folder, options.clone, yeses, make_starter)
    if not written.new:
        return "The starter is already there. Commit it and push the main branch."
    said = [f"Added {len(written.new)} files to {options.clone}."]
    if written.kept:
        said.append(f"Kept theirs as they are: {', '.join(written.kept)}.")
    said.append("Commit them on the main branch and push. Then run next.")
    return "\n".join(said)


def run_next(options: argparse.Namespace, api: str) -> str:
    """Return the next step as JSON."""
    if options.plan_stays:
        _refuse_unscoped(options.plan_stays)
    place = Place(_key(), api, options.repo, True)
    return json.dumps(look(place, options.plan_stays), indent=2)


def run_protect(options: argparse.Namespace, api: str) -> str:
    """Lock the main branch, and say how it stands."""
    client = Client(_key(), api)
    return lock(
        client,
        options.repo,
        lambda: reviewer_status.look(client, options.repo).connected,
    )


def _refuse_unscoped(folder: Path) -> None:
    """Stop when a folder doesn't hold a plan that went through the scope step.

    Raises:
        SetupError: It doesn't.
        OSError: The folder can't be read.
    """
    if "SCOPE.md" not in look_in_folder(folder).files:
        raise SetupError(NOT_A_PLAN.format(folder))


def look(place: Place, plan_stays: Path | None = None) -> dict[str, Any]:
    """Go down the steps, and stop at the first one that isn't proven.

    Args:
        place: The repo, and what asks GitHub about it.
        plan_stays: The folder with a plan that has to stay out of the repo.

    Raises:
        HelperError: GitHub failed, or the repo is out of reach.
    """
    client, repo = place.client, str(place.repo)
    empty = look_at_repo(client, repo)["empty"]
    files = frozenset() if empty else frozenset(files_on_github(client, repo))
    checks: tuple[tuple[str, Check], ...] = (
        ("Starter", lambda: _starter(place, files)),
        ("Checks", lambda: _checks(client, repo)),
        ("First pull request", lambda: _first_pull(place, files, plan_stays)),
        ("Reviewer", lambda: _reviewer(place, files)),
        ("Protection", lambda: _protection(client, repo)),
    )
    proven: list[dict[str, str]] = []
    for name, check in checks:
        found = check()
        if found.next:
            return _answer(proven, name, found)
        proven.append({"step": name, "proof": found.proof})
    return _answer(proven, "Done", Result(why="Every step is proven.", next=FINISHED))


def _answer(proven: list[dict[str, str]], step: str, found: Result) -> dict[str, Any]:
    """Name one step, and say nothing about the ones after it."""
    return {"proven": proven, "step": step, "why": found.why, "next": found.next}


def _starter(place: Place, files: frozenset[str]) -> Result:
    """See that the main branch holds the app's checks, which the starter brings.

    Someone can also bring an app in a pull request. The starter would run over that.
    """
    if files >= STARTER_FILES:
        return Result("The main branch holds the starter app and its checks.")
    if waiting := find_open_pull(place):
        return Result(why=f"{NO_STARTER.why} {waiting.why}", next=IN_A_PULL)
    return NO_STARTER


def _checks(client: Client, repo: str) -> Result:
    """See that the newest commit on the main branch passed."""
    commit = pick(client.request("GET", f"/repos/{repo}/commits/HEAD"), "sha")["sha"]
    found = read_checks(client, repo, commit)
    if found["state"] == PASSED:
        return Result(f"Every check on the main branch passed, on commit {commit[:7]}.")
    if found["state"] != FAILED:
        return RUNNING if found["checks"] else NOT_STARTED
    failed = [check["name"] for check in found["checks"] if check["state"] == FAILED]
    return Result(
        why=f"The main branch fails these checks: {', '.join(failed)}.",
        next="Find the cause with the ci-debugging skill, and fix it. The setup yes "
        "covers a fix straight on the main branch until the first pull request is "
        "merged.",
    )


def _first_pull(place: Place, files: frozenset[str], stays: Path | None) -> Result:
    """See that a pull request was merged, and where the plan is."""
    found = check_first_pull(place)
    if not found.proof:
        return found if found.waits else NO_PULL
    if files >= PLAN_FILES:
        return Result(f"{found.proof} The plan is on the main branch.")
    if stays:
        return Result(f"{found.proof} The plan stays out of the repo, in {stays}.")
    return NO_PLAN._replace(why=NO_PLAN.why.format(found.proof))


def _reviewer(place: Place, files: frozenset[str]) -> Result:
    """See that Claude reviews each pull request, and does it once."""
    if second := " and ".join(sorted(SECOND_REVIEWS & files)):
        return TWO_REVIEWS._replace(why=TWO_REVIEWS.why.format(second))
    return check_review_token(place)


def _protection(client: Client, repo: str) -> Result:
    """See that GitHub refuses a merge without checks, where the plan allows it."""
    found = look_at_protection(client, repo)
    if found["enforced"]:
        return Result(found["about"])
    if found["choices"]:
        # Nothing here can lock it, so it's said and not left waiting.
        return Result(" ".join([found["about"], "Their choices:", *found["choices"]]))
    return Result(why=found["about"], next=LOCK_IT)


def _key() -> str:
    """Return the key that Claude has for GitHub.

    Raises:
        SetupError: There is none.
    """
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        raise SetupError(NO_KEY)
    return key


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(
        description="Set up an app's repo, one proven step at a time."
    )
    commands = parser.add_subparsers(required=True)
    choose = commands.add_parser("choose", help="write the page their yes covers")
    choose.set_defaults(run=run_choose)
    choose.add_argument("--readers", choices=READERS, required=True)
    choose.add_argument(
        "--parts",
        required=True,
        help="the languages, like python:backend,typescript:frontend, or one alone",
    )
    choose.add_argument("--license", choices=LICENSES, default="none")
    choose.add_argument("--holder", default="", help="who holds the MIT license")
    starter = commands.add_parser("starter", help="add the starter to an empty repo")
    starter.set_defaults(run=run_starter)
    starter.add_argument("--to", dest="clone", type=Path, required=True)
    starter.add_argument("--scope-yes", help="their yes to the scope, by id or time")
    starter.add_argument("--setup-yes", help="their yes to SETUP.md, by id or time")
    following = commands.add_parser("next", help="name the step that comes next")
    following.set_defaults(run=run_next)
    following.add_argument(
        "--plan-stays",
        type=Path,
        metavar="APP",
        help="the folder with the plan, if it has to stay out of the repo",
    )
    protect = commands.add_parser("protect", help="lock the main branch")
    protect.set_defaults(run=run_protect)
    for command in (choose, starter):
        command.add_argument("--folder", type=Path, required=True)
    for command in (choose, following, protect):
        command.add_argument("--repo", type=repo_name, required=True)
    return parser


def main(argv: list[str] | None = None, api: str = API) -> int:
    """Run one command, or say why it wasn't done."""
    options = build_parser().parse_args(argv)
    try:
        print(options.run(options, api))
    except HelperError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    except (SetupError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
