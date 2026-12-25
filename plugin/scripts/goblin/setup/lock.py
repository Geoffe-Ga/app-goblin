"""Lock the main branch, so that no change skips its checks and its review."""

from collections.abc import Callable
from http import HTTPStatus
from typing import Any

from goblin.gate.protection import look_at_protection
from goblin.github.client import Client, GitHubError
from goblin.setup.choices import SetupError

REVIEW = "Claude review"
# The review starts only after every check passed, and says so on the same commit.
# Asking for it alone means that renaming a check can't lock everybody out.
RULES: dict[str, Any] = {
    "name": "App Goblin: main branch",
    "target": "branch",
    "enforcement": "active",
    "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
    "rules": [
        {"type": "deletion"},
        {"type": "non_fast_forward"},
        {
            "type": "pull_request",
            "parameters": {
                "required_approving_review_count": 0,
                "dismiss_stale_reviews_on_push": False,
                "require_code_owner_review": False,
                "require_last_push_approval": False,
                "required_review_thread_resolution": False,
            },
        },
        {
            "type": "required_status_checks",
            "parameters": {
                "strict_required_status_checks_policy": False,
                "required_status_checks": [{"context": REVIEW}],
            },
        },
    ],
}
LOCKED = (
    "The main branch is locked. A change gets in through a pull request, after its "
    "checks and Claude's review pass."
)
NO_REVIEWER = (
    "Claude's reviewer isn't connected yet. The lock waits for its review, so nothing "
    "could be merged. Connect it first, with the connect-reviewer skill."
)
BY_HAND = (
    "GitHub doesn't let this session change the repo's settings ({}). The person can "
    "lock it at https://github.com/{}/settings/rules. The repo-setup skill has the "
    "steps in references/protection.md."
)
NO_RIGHT = (HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND)


def lock(client: Client, repo: str, is_connected: Callable[[], bool]) -> str:
    """Turn the lock on, unless there is one, and say how it stands.

    Args:
        client: What asks GitHub.
        repo: The repo as owner/name.
        is_connected: Says whether Claude's reviewer works in this repo.

    Raises:
        SetupError: It can't be locked, and why.
        GitHubError: GitHub failed.
    """
    now = look_at_protection(client, repo)
    if now["enforced"]:
        return str(now["about"])
    if now["enforced"] is None or now["choices"]:
        choices = [f"- {choice}" for choice in now["choices"]]
        raise SetupError("\n".join([now["about"], *choices]))
    if not is_connected():
        raise SetupError(NO_REVIEWER)
    try:
        client.request("POST", f"/repos/{repo}/rulesets", RULES)
    except GitHubError as error:
        if error.status in NO_RIGHT and not error.rate_limited:
            raise SetupError(BY_HAND.format(error.reason, repo)) from error
        raise
    return LOCKED
