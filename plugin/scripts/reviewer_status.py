"""Say whether Claude's reviewer is connected to a repo, or which step is missing.

Exit codes: 0 answered, 1 GitHub failed or no key, 2 wrong command, 3 repo out of reach.
"""

import argparse
import json
import os
import re
import sys
from http import HTTPStatus
from typing import Any, NamedTuple

from goblin.github.client import API, Client, GitHubError
from goblin.github.repo import OutOfReachError, is_no_access, repo_name

WORKFLOW = "claude-review.yml"
REVIEW_TITLE = re.compile(r"Review of ([0-9a-f]{40})")
STATUS_NAME = "Claude review"
RUNS_TO_READ = 10
WORKFLOWS = ".github/workflows"
# Each of these has Claude review every pull request too. The generator brings the
# first one, and Claude Code's /install-github-app the second.
SECOND_REVIEWS = frozenset(
    f"{WORKFLOWS}/{name}" for name in ("code-review.yml", "claude-code-review.yml")
)

# What the review's scripts leave on a commit.
WAITING = "Waiting for the reviewer to be connected"
VERDICTS = ("Looks good", "Good, with comments to file", "Changes requested")
BROKE_OFF = ("The review ended without a verdict", "Reviewing this commit")

INSTALL = "Install the reviewer's files, then merge them into the main branch."
TURN_ON = "Turn on the Claude review workflow at https://github.com/{repo}/actions."
OPEN_ONE = (
    "Open a pull request, let its checks pass, and keep it open until its review "
    "ends. A review needs one that's still open."
)
TAKE_OUT = (
    "Take {files} out of the main branch, in a small pull request. With a second "
    "review, each pull request costs twice, and its file can fail the app's checks. "
    "This reviewer starts only once those pass."
)
WAIT = "A review is running. Look again in a few minutes."
CONNECT_IT = (
    "Save the token at https://github.com/{repo}/settings/secrets/actions/new, "
    "named CLAUDE_CODE_OAUTH_TOKEN. It goes there and never in the chat. "
    "Then try the last review again."
)
READ_LOG = (
    "The last review broke off. Its log says why. The usual causes are a token "
    "that was cut short or has expired, and a Claude limit that ran out."
)
REPEAT_BY_HAND = (
    "GitHub doesn't let this session repeat a review. Open the run and press "
    "Re-run all jobs, or push a small change to an open pull request."
)
CONNECTED = "The reviewer is connected. Nothing is left to do."


class State(NamedTuple):
    """How far the connection got, and what comes next."""

    connected: bool
    step: str
    next: str
    run: str = ""
    run_id: int | None = None


def workflow_state(client: Client, repo: str) -> str:
    """Return the review workflow's state, or nothing if it isn't there."""
    try:
        found = client.request("GET", f"/repos/{repo}/actions/workflows/{WORKFLOW}")
    except GitHubError as error:
        if error.status == HTTPStatus.NOT_FOUND:
            return ""
        raise
    return str(found["state"])


def review_runs(client: Client, repo: str) -> list[dict[str, Any]]:
    """Return the newest runs that set out to review a commit, newest first."""
    path = f"/repos/{repo}/actions/workflows/{WORKFLOW}/runs?per_page=100"
    return [
        run
        for run in client.request("GET", path)["workflow_runs"]
        if REVIEW_TITLE.fullmatch(run["display_title"])
        and run["conclusion"] not in {"skipped", "cancelled"}
    ][:RUNS_TO_READ]


def what_it_said(client: Client, repo: str, run: dict[str, Any]) -> str:
    """Return the text a run left on its commit, or nothing.

    A repeated run keeps its address, so what it left the first time is passed
    over. A repeat leaves nothing when its pull request has closed.
    """
    commit = run["display_title"].split()[-1]
    path = f"/repos/{repo}/commits/{commit}/statuses?per_page=100"
    texts = (
        str(status["description"])
        for status in client.request("GET", path)
        if status["context"] == STATUS_NAME
        and status["target_url"] == run["html_url"]
        and status["created_at"] >= run["run_started_at"]
    )
    return next(texts, "")


def last_answer(client: Client, repo: str, runs: list[dict[str, Any]]) -> State:
    """Learn from the newest of these reviews that left an answer."""
    for run in runs:
        said = what_it_said(client, repo, run)
        if said in VERDICTS:
            return State(True, "done", CONNECTED, run["html_url"])
        if said == WAITING:
            advice = CONNECT_IT.format(repo=repo)
            return State(False, "token", advice, run["html_url"], run["id"])
        if said:
            return State(False, "read the log", READ_LOG, run["html_url"], run["id"])
    return State(False, "open a pull request", OPEN_ONE)


def read_runs(client: Client, repo: str) -> State:
    """Judge by the finished reviews, and wait only when they don't settle it."""
    runs = review_runs(client, repo)
    finished = [run for run in runs if run["status"] == "completed"]
    state = last_answer(client, repo, finished)
    if state.connected or len(finished) == len(runs):
        return state
    running = next(run for run in runs if run["status"] != "completed")
    return State(False, "wait", WAIT, running["html_url"])


def find_second_reviews(client: Client, repo: str) -> str:
    """Return the names of other workflows that review everything, or nothing."""
    try:
        found = client.request("GET", f"/repos/{repo}/contents/{WORKFLOWS}")
    except GitHubError as error:
        if error.status == HTTPStatus.NOT_FOUND:
            return ""
        raise
    return " and ".join(sorted(SECOND_REVIEWS & {each["path"] for each in found}))


def tell_of_a_second(state: State, files: str) -> State:
    """Put the other review first, or beside the answer once this one works."""
    advice = TAKE_OUT.format(files=files)
    if state.connected:
        return state._replace(next=f"{CONNECTED} {advice}")
    return State(False, "take out", advice)


def look(client: Client, repo: str) -> State:
    """Find the first step that's missing.

    Raises:
        OutOfReachError: There is no such repo, or no access to it.
        GitHubError: GitHub failed in another way.
    """
    try:
        client.request("GET", f"/repos/{repo}")
    except GitHubError as error:
        if is_no_access(error):
            raise OutOfReachError(repo, error) from error
        raise
    state = workflow_state(client, repo)
    if not state:
        return State(False, "install", INSTALL)
    if state != "active":
        return State(False, "turn on", TURN_ON.format(repo=repo))
    found = read_runs(client, repo)
    second = find_second_reviews(client, repo)
    return tell_of_a_second(found, second) if second else found


def try_again(client: Client, repo: str, state: State) -> State:
    """Run the last review again when it stopped before a verdict."""
    if state.run_id is None:
        return state
    try:
        client.request("POST", f"/repos/{repo}/actions/runs/{state.run_id}/rerun")
    except GitHubError as error:
        if error.status == HTTPStatus.FORBIDDEN and not error.rate_limited:
            return State(False, "repeat by hand", REPEAT_BY_HAND, state.run)
        raise
    return State(False, "wait", WAIT, state.run)


def main(argv: list[str] | None = None, api: str = API) -> int:
    """Print the answer as JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=repo_name, help="owner/name")
    parser.add_argument(
        "--try-again", action="store_true", help="repeat a review that broke off"
    )
    options = parser.parse_args(argv)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    client = Client(key, api)
    try:
        state = look(client, options.repo)
        if options.try_again:
            state = try_again(client, options.repo, state)
    except (OutOfReachError, GitHubError) as error:
        print(error, file=sys.stderr)
        return 3 if isinstance(error, OutOfReachError) else 1
    answer = state._asdict()
    del answer["run_id"]
    print(json.dumps(answer, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
