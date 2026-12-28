"""Say which steps of first-time setup are proven, and name the next one only.

    python3 setup_status.py
    python3 setup_status.py --repo owner/name

It only looks. Accounts, apps and tokens are the person's to set up. A step that
can't be seen from here is left out of "proven" and never called done.

Exit codes: 0 answered, 1 GitHub failed, 2 wrong command.
"""

import argparse
import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from typing import Any, NamedTuple

import reviewer_status
from goblin.github.client import API, Client, GitHubError, HelperError, pick
from goblin.github.issues import is_trusted
from goblin.github.pages import read_all
from goblin.github.repo import is_no_access, repo_name

APP = "claude"
INSTALL_APP = (
    "Install the Claude GitHub App at https://github.com/apps/claude/installations/new"
)
ADD_THE_REPO = f"{INSTALL_APP}, and choose this repo for it."
NO_REPO_YET = (
    f"{INSTALL_APP}. On an account with no repos, choose all of them, so that the "
    "app's own is in as soon as it's made."
)
CHECK_NAME = (
    "Check the name first. If it's right, open the Claude GitHub App in GitHub's "
    "settings, under Applications, and add the repo there."
)


class Result(NamedTuple):
    """What one check found. With a next thing to do, the path stops there.

    A check with neither a proof nor a next thing couldn't see its step, and says
    so by leaving both empty. Waits is for a step that somebody already began, so
    that nobody begins it a second time.
    """

    proof: str = ""
    why: str = ""
    next: str = ""
    waits: bool = False


@dataclass
class Place:
    """Where to look, and what was found there. Each question is asked once."""

    key: str
    api: str
    repo: str | None
    in_claude: bool

    @cached_property
    def client(self) -> Client:
        """Return what sends the requests."""
        return Client(self.key, self.api)

    @cached_property
    def pulls(self) -> list[dict[str, Any]]:
        """Return every pull request of the repo, the first one first."""
        found = read_all(self.client, f"/repos/{self.repo}/pulls", state="all")
        return sorted(found, key=lambda pull: int(pull["number"]))

    @cached_property
    def facts(self) -> dict[str, Any] | None:
        """Return GitHub's description of the repo, or None if it's out of reach."""
        found = _try(self.client, f"/repos/{self.repo}") if self.repo else None
        if found is None or isinstance(found, GitHubError):
            return None
        return pick(found, "private", "permissions")

    @property
    def unreachable(self) -> str:
        """Say why a repo that was named can't be used."""
        return (
            f"Can't reach {self.repo}: the name is wrong, or the Claude GitHub App "
            "wasn't given this repo."
        )


def _try(client: Client, path: str) -> Any:
    """Return GitHub's answer, or its refusal if this key may not ask.

    Raises:
        GitHubError: GitHub is busy or broken, which says nothing about a step.
    """
    try:
        return client.request("GET", path)
    except GitHubError as error:
        if is_no_access(error):
            return error
        raise


def check_plan(place: Place) -> Result:
    """See that Claude runs this. It sets this mark, and nothing here names a plan."""
    if place.in_claude:
        return Result("Claude can run code here, and that's what building takes.")
    return Result(
        why="This didn't run inside Claude, so it can't tell which plan there is.",
        next="Start App Goblin from Claude. Building takes the Pro plan or a higher "
        "one.",
    )


def check_account(place: Place) -> Result:
    """Ask GitHub whose key this is."""
    then = "Make a GitHub account if there's none yet, then connect it to Claude."
    if not place.key:
        return Result(why="Claude isn't connected to GitHub in this chat.", next=then)
    found = _try(place.client, "/user")
    if isinstance(found, GitHubError):
        return Result(why=f"GitHub doesn't say who this is. {found}", next=then)
    return Result(f"Claude is connected to GitHub as {pick(found, 'login')['login']}.")


def check_app(place: Place) -> Result:
    """Look for Claude's app in GitHub's list, or for a private repo it opened.

    Duet doesn't let a session read the list. A public repo proves nothing,
    because anybody can read one.
    """
    listed = _is_app_listed(place.client)
    if listed:
        return Result("GitHub lists the app as installed.")
    if place.facts and place.facts["private"]:
        return Result(
            f"Claude can reach {place.repo}, which is private. That takes the app, or "
            "a key of the person's own."
        )
    if place.facts and listed is None:
        return Result()
    if place.repo and not place.facts:
        return Result(why=place.unreachable, next=ADD_THE_REPO)
    if listed is None:
        return Result(
            why="This session can't see which apps are installed.",
            next=f"{NO_REPO_YET} Then run this again with --repo OWNER/NAME, which "
            "is how it's checked here.",
        )
    return Result(
        why="GitHub doesn't list the app as installed.",
        next=ADD_THE_REPO if place.repo else NO_REPO_YET,
    )


def _is_app_listed(client: Client) -> bool | None:
    """Say whether GitHub lists Claude's app, or None if this key can't see."""
    try:
        apps = read_all(client, "/user/installations", inside="installations")
    except GitHubError as error:
        if is_no_access(error):
            return None
        raise
    return any(app["app_slug"] == APP and not app["suspended_at"] for app in apps)


def check_repo(place: Place) -> Result:
    """See that there's a repo and that the person may change it."""
    if not place.repo:
        return Result(
            why="No repo was named.",
            next="Show what it costs and what a public repo lets people see, if they "
            "haven't seen both. Then make a repo for the app, or name the one there "
            "is, and run this again with --repo OWNER/NAME.",
        )
    if not place.facts:
        return Result(why=place.unreachable, next=CHECK_NAME)
    if not place.facts["permissions"].get("push"):
        return Result(
            why=f"This account can read {place.repo} and can't change it.",
            next="Use a repo of the person's own, or ask its owner for write access.",
        )
    return Result(f"This account may change {place.repo}.")


def find_open_pull(place: Place) -> Result | None:
    """Look for a pull request that waits to be merged.

    Anyone can open one on a public repo, and nobody should merge a stranger's.
    """
    for pull in place.pulls:
        if pull["state"] == "open" and is_trusted(pull):
            return Result(
                why=f"Pull request #{pull['number']} is open.",
                next=f"Read {pull['html_url']} and press Merge once its checks are "
                "green.",
                waits=True,
            )
    return None


def check_first_pull(place: Place) -> Result:
    """Look for a merged pull request, or for one that waits to be merged."""
    for pull in place.pulls:
        if pull["merged_at"]:
            return Result(f"Pull request #{pull['number']} is merged.")
    return find_open_pull(place) or Result(
        why="No pull request has been merged yet.",
        next="Claude opens a small one. If GitHub refuses it, the Claude GitHub App "
        "wasn't given this repo.",
    )


def check_review_token(place: Place) -> Result:
    """Ask the script that knows how far the reviewer is."""
    state = reviewer_status.look(place.client, str(place.repo))
    if state.connected:
        return Result(state.next)
    return Result(why="Claude's reviewer isn't connected yet.", next=state.next)


CHECKS: tuple[tuple[str, Callable[[Place], Result]], ...] = (
    ("Claude plan", check_plan),
    ("GitHub account", check_account),
    ("Claude GitHub App", check_app),
    ("Repo", check_repo),
    ("First pull request", check_first_pull),
    ("Review token", check_review_token),
)
LAST = "Railway"
LATER = Result(
    why="Railway keeps an app online, and this script can't look there.",
    next="Nothing to do now. It comes when the app first goes live.",
)


def look(place: Place) -> dict[str, Any]:
    """Go down the path and stop at the first step that isn't proven.

    Raises:
        HelperError: GitHub failed, or part of a list is missing.
    """
    proven: list[dict[str, str]] = []
    for name, check in CHECKS:
        result = check(place)
        if result.next:
            return _answer(proven, name, result)
        if result.proof:
            proven.append({"step": name, "proof": result.proof})
    return _answer(proven, LAST, LATER)


def _answer(proven: list[dict[str, str]], step: str, result: Result) -> dict[str, Any]:
    """Put one step into words, with nothing about the ones after it."""
    return {"proven": proven, "step": step, "why": result.why, "next": result.next}


def main(argv: list[str] | None = None, api: str = API) -> int:
    """Print the next step as JSON."""
    parser = argparse.ArgumentParser(
        description="Say which steps of first-time setup are proven, and what's next."
    )
    parser.add_argument("--repo", type=repo_name, help="the app's repo, as owner/name")
    repo = parser.parse_args(argv).repo
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    place = Place(key, api, repo, os.environ.get("CLAUDECODE") == "1")
    try:
        answer = look(place)
    except HelperError as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(answer, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
