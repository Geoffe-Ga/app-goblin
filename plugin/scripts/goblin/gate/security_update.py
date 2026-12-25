"""Let a security fix through that changes nothing but a package's version.

The spec asks for the owner's yes to every pull request, with this one exception.
It covers the rule about the issue and the rule about risky changes. The checks, the
review and the other rules still count.
"""

from datetime import UTC, datetime
from functools import wraps

from goblin.gate.parts import NO, YES, Answer, PullRequest, Rule
from goblin.github.client import Client, HelperError
from goblin.safety.registries import NoAnswerError, fetch_json
from goblin.scans.approve import needs_no_yes
from goblin.scans.version_only import MoreThanAVersionError

GOES_AHEAD = "It only updates {}, which fixes a known warning."
NOT_CHECKED_NOW = "{} It may be a security update, but that can't be checked now: {}."


def unless_security_update(rule: Rule) -> Rule:
    """Turn a rule's no into a yes for a security fix that changes only a version."""

    @wraps(rule)
    def ask(client: Client, pull: PullRequest) -> Answer:
        answer = rule(client, pull)
        return _look_again(client, pull, answer) if answer.answer == NO else answer

    return ask


def _look_again(client: Client, pull: PullRequest, answer: Answer) -> Answer:
    """Keep the no, unless GitHub and the package's registry both clear it."""
    wanted = (pull.number, pull.commit)
    try:
        updates = needs_no_yes(client, pull.repo, wanted, fetch_json, datetime.now(UTC))
    except NoAnswerError as error:
        reason = str(error).rstrip(".")
        return Answer(NO, NOT_CHECKED_NOW.format(answer.reason, reason))
    except (MoreThanAVersionError, HelperError):
        return answer
    listed = ", ".join(f"{each.name} {each.old} to {each.new}" for each in updates)
    return Answer(YES, GOES_AHEAD.format(listed))
