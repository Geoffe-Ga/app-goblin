"""Say whether GitHub itself keeps an unchecked pull request from merging.

The gate only advises. Where GitHub protects the main branch, a merge that
skips the gate is refused. Free private repos don't have that.
"""

from http import HTTPStatus
from typing import Any
from urllib.parse import quote as escape

from goblin.github.client import Client, GitHubError, HelperError, pick

CHECKS = "required_status_checks"
ENFORCED = "GitHub protects the main branch, so a merge can't skip its checks."
TURNED_OFF = (
    "GitHub could keep a merge from skipping its checks here, and that's turned off. "
    "The switch is at https://github.com/{}/settings/branches."
)
NOT_ON_THIS_PLAN = (
    "GitHub can't protect the main branch here, because this repo is private and on "
    "a free plan. A merge that skips this gate would go through."
)
UNKNOWN = "It isn't clear whether GitHub protects the main branch. {}"
CHOICES = (
    "Make the repo public. That's free, and anyone can then read all of its code, "
    "its history and its planning files, interview answers included.",
    "Pay for a GitHub plan that protects private repos: GitHub Pro for your own "
    "account, or GitHub Team for an organization. Look at what it costs at "
    "https://github.com/pricing before you choose.",
    "Keep it private and free, and press Merge yourself each time this says safe.",
)


def look_at_protection(client: Client, repo: str) -> dict[str, Any]:
    """Return whether GitHub enforces anything, why not, and the ways on.

    This never changes what the gate decides, so a failure is only reported.
    """
    try:
        return _look(client, repo)
    except HelperError as error:
        return _say(None, UNKNOWN.format(error))


def _say(
    enforced: bool | None, about: str, choices: tuple[str, ...] = ()
) -> dict[str, Any]:
    return {"enforced": enforced, "about": about, "choices": list(choices)}


def _look(client: Client, repo: str) -> dict[str, Any]:
    """Ask GitHub which checks the main branch insists on."""
    facts = pick(client.request("GET", f"/repos/{repo}"), "default_branch")
    branch = escape(facts["default_branch"], safe="")
    try:
        rules = client.request("GET", f"/repos/{repo}/rules/branches/{branch}")
    except GitHubError as error:
        # GitHub answers 403 to a key without the right to ask, too. Only its
        # words tell the two apart.
        no_right = error.status == HTTPStatus.FORBIDDEN
        if no_right and "upgrade to github" in error.reason.lower():
            return _say(False, NOT_ON_THIS_PLAN, CHOICES)
        raise
    found = client.request("GET", f"/repos/{repo}/branches/{branch}")
    # GitHub has two ways to protect a branch, and this is the older one.
    older = (pick(found, "protection")["protection"] or {}).get(CHECKS) or {}
    newer = [rule for rule in rules if pick(rule, "type")["type"] == CHECKS]
    if newer or older.get("contexts"):
        return _say(True, ENFORCED)
    return _say(False, TURNED_OFF.format(repo))
