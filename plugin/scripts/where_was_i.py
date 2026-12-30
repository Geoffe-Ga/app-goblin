"""Say which step an app is on, why, and what comes next, in JSON.

Exit codes: 0 done, 1 the folder or GitHub can't be read, 2 wrong command, 3 repo
out of reach. A place that can't be read is never reported as a new app.
"""

import argparse
import json
import os
import sys
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import reviewer_status
from goblin.github.client import API, Client, HelperError
from goblin.github.repo import repo_name
from goblin.own_use.check_back import note_for
from goblin.scope.without_code import list_by_hand
from goblin.setup.expiry import look_at_token
from goblin.state.github_state import (
    check_state_file,
    has_merged_pull,
    is_clean_up,
    is_epic,
    read_work,
    sum_up,
    sum_up_clean_up,
)
from goblin.state.look import look_in_folder, look_in_repo
from goblin.state.resume import Task, next_issue, started_work
from goblin.state.steps import Found, name_the_step
from goblin.status.pause import paused_task

TAKE_OVER = (
    "It looks as if a chat without code wrote {}. Run take_over.py on this folder "
    "first, and then this script again."
)
NOT_FILED = (
    "No issue holds the plan yet. When this is done, file the epic before any other "
    "code is written."
)
SKILLS = Path(__file__).resolve().parent.parent / "skills"


def build_parser() -> argparse.ArgumentParser:
    """Describe the two places to look."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, help="the app's folder on this computer")
    parser.add_argument("--repo", type=repo_name, help="the app's repo, as owner/name")
    return parser


def look(client: Client, options: argparse.Namespace) -> Found:
    """Look in the place that was named. With both, GitHub outranks the folder."""
    if not options.repo:
        return look_in_folder(options.folder)
    on_github = look_in_repo(client, options.repo)
    if on_github.files or not options.folder:
        return on_github
    # The repo doesn't hold the plan yet, so it isn't set up. Code can come first,
    # because repo setup makes the scaffold before it moves the plan in.
    waiting = look_in_folder(options.folder)
    if (
        on_github.half_built
        and "SCOPE.md" in waiting.files
        and has_merged_pull(client, options.repo)
    ):
        # Building went on without the plan, so the issues say how far it is.
        return replace(waiting, has_repo=True, half_built=False, apart=True)
    return waiting if waiting.files or waiting.half_built else on_github


def read_the_repo(client: Client, repo: str, found: Found, task: Task) -> Task:
    """Read on GitHub how far a planned or a half-built app has come."""
    if task.step.step == "Epic":
        # Planning is finished, so the issues say how far the work is.
        return after_planning(client, repo, found, read_work(client, repo))
    return after_the_leaks(client, repo, found) if found.half_built else task


def find_step(
    client: Client, options: argparse.Namespace, today: date
) -> dict[str, Any]:
    """Name the step, where to work, and what's wrong with the state file."""
    found = look(client, options)
    task, note = Task(name_the_step(found)), say_take_over(options.folder)
    if options.repo:
        task = read_the_repo(client, options.repo, found, task)
        note = note or check_state_file(client, options.repo, task.step)
        note = add_token_note(client, options.repo, today, note)
        if "LAUNCH.md" in found.files:
            note = _join(note, note_for(client, options.repo, today))
        # Nothing in a half-built app is touched before the rescue has begun.
        is_new = task.step.skill == "rescue-audit"
        started = None if is_new else started_work(client, options.repo)
        if started and task.step.step == "Epic":
            note = _join(note, NOT_FILED)
        # A pause stops only what's new.
        task = started or paused_task(client, options.repo) or task
    more = {"where": task.where, "note": note, "sensitive": found.sensitive}
    return task.step.as_dict() | more


def say_take_over(folder: Path | None) -> str | None:
    """Say which files in the folder were written where no code could run."""
    names = list_by_hand(folder) if folder else []
    return TAKE_OVER.format(" and ".join(names)) if names else None


def add_token_note(
    client: Client, repo: str, today: date, note: str | None
) -> str | None:
    """Add a sentence when the review token runs out soon, or nobody knows when."""
    said = look_at_token(
        client, repo, today, lambda: reviewer_status.look(client, repo).connected
    )
    return _join(note, said)


def _join(*notes: str | None) -> str | None:
    """Put notes in one line, or return nothing when there are none."""
    return " ".join(filter(None, notes)) or None


def after_planning(client: Client, repo: str, found: Found, work: list[Any]) -> Task:
    """Name the step from the issues, and the issue to build if one is open."""
    issues = sum_up(work)
    if found.apart and not any(map(is_epic, work)):
        # A fix can have an issue too. Only an epic shows that the plan was filed.
        issues = "none"
    if issues == "open":
        task = next_issue(client, repo, work)
        if found.apart:
            # The lane goes by a plan on the main branch, and here there's none.
            return replace(task, step=replace(task.step, skill="drain"))
        return task
    return Task(name_the_step(replace(found, issues=issues)))


def after_the_leaks(client: Client, repo: str, found: Found) -> Task:
    """Name the step of a rescue, and the issue to build if its clean-up has begun.

    Other issues in the repo were there before the rescue, and nobody agreed to them.
    """
    work = [each for each in read_work(client, repo) if is_clean_up(each)]
    clean_up = sum_up_clean_up(work)
    if clean_up == "open":
        return next_issue(client, repo, work)
    return Task(name_the_step(replace(found, clean_up=clean_up)))


def skill_here(name: str, skills: Path = SKILLS) -> str | None:
    """Return the skill's name if this version of the plugin has it."""
    return name if (skills / name / "SKILL.md").is_file() else None


def main(
    argv: list[str] | None = None, api: str = API, today: date | None = None
) -> int:
    """Print the step, or say what couldn't be read."""
    parser = build_parser()
    options = parser.parse_args(argv)
    if not (options.folder or options.repo):
        parser.error("name the app's folder, its repo, or both")
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if options.repo and not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    try:
        today = today or datetime.now(UTC).date()
        step = find_step(Client(key or "", api), options, today)
    except HelperError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    except OSError as error:
        print(f"Can't read {error.filename}: {error.strerror}.", file=sys.stderr)
        return 1
    print(json.dumps(step | {"skill": skill_here(step["skill"])}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
