"""Send one push a round, once everything in it was checked.

A round is a push, the checks and the review. Each push starts a new one and costs a
run of the checks, so a round's fixes go out together.
"""

from pathlib import Path
from typing import Any

from goblin.github.client import Client
from goblin.github.repo import look_at_repo
from goblin.lane.checkpoint import drop_save, refuse_unknown_save
from goblin.lane.clone import (
    REMOTE,
    find_branch,
    find_ref,
    git,
    refuse_loose_changes,
    refuse_secrets,
)
from goblin.lane.outgoing import refuse_workflows
from goblin.lane.rules import RefusedError, find_builds
from goblin.lane.where import look_at_pull
from goblin.safety.secrets import GitError, run_git

STILL_RUNNING = (
    "GitHub is still looking at the last push. Wait until it's done, and then fix "
    "everything it found in one push."
)
IS_READY = (
    "Pull request #{} is ready to merge, and a push would start over. Merge it, and "
    "file an issue for what's left."
)
NOT_TAKEN = (
    "GitHub didn't take the push. If somebody else pushed to {}, bring their commits "
    "in first, and never push over them."
)


def push_round(
    client: Client, repo: str, clone: Path, settled: frozenset[str] = frozenset()
) -> dict[str, Any]:
    """Push the branch you're on, once the last round is over and nothing leaks.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        clone: A clone of it, on the branch of the issue.
        settled: Places that the person says hold no secret.

    Raises:
        RefusedError: The push has to wait, and why.
        HelperError: GitHub failed.
    """
    main = str(look_at_repo(client, repo)["default_branch"])
    branch = find_branch(repo, clone, main)
    refuse_loose_changes(clone)
    git(clone, "fetch", "--quiet", "--prune", REMOTE)
    refuse_unknown_save(clone, branch)
    commit = git(clone, "rev-parse", "HEAD")
    there = find_ref(clone, f"refs/remotes/{REMOTE}/{branch}")
    unanswered = _finish_round(client, repo, branch, is_new=commit != there)
    if commit != there:
        refuse_secrets(clone, commit, settled)
        refuse_workflows(clone, main, commit)
        try:
            run_git(clone, "push", "--quiet", REMOTE, f"{commit}:refs/heads/{branch}")
        except GitError as error:
            raise RefusedError(NOT_TAKEN.format(branch)) from error
    drop_save(clone, branch)
    return {
        "pushed": commit != there,
        "branch": branch,
        "commit": commit,
        "unanswered": unanswered,
    }


def _finish_round(client: Client, repo: str, branch: str, *, is_new: bool) -> list[int]:
    """Return the comments to answer, once the last round is over.

    Without anything new, no push follows, and so there's nothing to wait for.
    """
    builds = [pull for pull in find_builds(client, repo) if pull["branch"] == branch]
    if not builds:
        return []
    found = look_at_pull(client, repo, builds[0])
    if is_new and found["running"]:
        raise RefusedError(STILL_RUNNING)
    if is_new and found["step"] == "merge":
        raise RefusedError(IS_READY.format(found["pull_request"]))
    return list(found["unanswered"])
