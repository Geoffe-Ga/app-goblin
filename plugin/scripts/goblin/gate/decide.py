"""Ask all six merge rules about one commit. Only six times yes is safe.

The rules are in docs/goblin/SPEC.md, under "How merging stays trustworthy".
"""

from collections.abc import Sequence
from typing import Any

from goblin.gate.parts import NOT_CHECKED, YES, Answer, PullRequest, Rule
from goblin.gate.risk import leaves_the_gate_alone, no_risky_change
from goblin.gate.rules import (
    closes_an_approved_issue,
    every_check_passed,
    nothing_is_in_the_way,
)
from goblin.gate.security_update import unless_security_update
from goblin.gate.verdict_rule import the_review_agrees
from goblin.github.client import Client, HelperError, pick

RULES: tuple[tuple[str, Rule], ...] = (
    (
        "It closes an approved issue.",
        unless_security_update(closes_an_approved_issue),
    ),
    ("Every check passed on this commit.", every_check_passed),
    ("The newest review of this commit agrees.", the_review_agrees),
    (
        "It has no conflict, and every comment on the code has an answer.",
        nothing_is_in_the_way,
    ),
    (
        "It makes no risky change that nobody agreed to.",
        unless_security_update(no_risky_change),
    ),
    ("It leaves the rules, the workflows and the gate alone.", leaves_the_gate_alone),
)


def find_pull(client: Client, repo: str, number: int) -> PullRequest:
    """Return a pull request at the commit it has now.

    Raises:
        GitHubError: It couldn't be read.
    """
    found = client.request("GET", f"/repos/{repo}/pulls/{number}")
    parts = pick(found, "head", "title", "body")
    # The title becomes the commit's first line, where GitHub reads it too.
    text = f"{parts['title']}\n{parts['body'] or ''}"
    return PullRequest(repo, number, pick(parts["head"], "sha")["sha"], text)


def decide(
    client: Client,
    repo: str,
    number: int,
    rules: Sequence[tuple[str, Rule]] = RULES,
    message: str | None = None,
) -> dict[str, Any]:
    """Return safe or not, the commit that was judged, and each rule's reason.

    The message is the person's yes to the epic, which the caller read in chat.

    Raises:
        GitHubError: The pull request itself couldn't be read.
    """
    pull = find_pull(client, repo, number)._replace(message=message)
    answers = [_ask(rule, client, pull) for _, rule in rules]
    return {
        "repo": repo,
        "pull_request": number,
        "commit": pull.commit,
        "safe": all(answer.answer == YES for answer in answers),
        "rules": [
            {"rule": place, "about": about} | answer._asdict()
            for place, ((about, _), answer) in enumerate(
                zip(rules, answers, strict=True), 1
            )
        ],
    }


def _ask(rule: Rule, client: Client, pull: PullRequest) -> Answer:
    """Ask one rule. One that can't find out hasn't said yes."""
    try:
        return rule(client, pull)
    except HelperError as error:
        return Answer(NOT_CHECKED, str(error))
