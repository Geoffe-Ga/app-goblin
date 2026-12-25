"""Keep every finding waiting for a yes, apart from one kind of update.

A scan's issue is a bot's, and a bot is nobody's word. A yes turns it into an issue of
the person's own, and that's what gets built. The one exception is an update that only
changes the version of a package that's already in use, to the one that fixes a
published security warning.
"""

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote as escape

from goblin.approvals.source import Yes
from goblin.github.client import Client, HelperError, pick
from goblin.github.issues import create_issue, edit_issue, is_trusted, read_issue
from goblin.safety.packages import Wanted, check
from goblin.safety.registries import REGISTRIES, Fetch
from goblin.scans.filing import MARKED
from goblin.scans.version_only import MoreThanAVersionError, Update, find_updates
from goblin.state.look import bytes_on_github

# GitHub stops listing files here, so a longer change can't be seen whole.
MOST_FILES = 300
WORK = """\
The person said yes to #{number}, which a scheduled scan found.

{body}

**Done means**

- [ ] What it describes doesn't happen any more
- [ ] A test fails without the fix and passes with it

Their yes: chat:{message}
"""


class FindingError(HelperError):
    """This finding can't be approved, and the message says why."""


@dataclass(frozen=True)
class Shown:
    """A finding as the person sees it."""

    number: int
    title: str
    body: str
    finding: str

    @property
    def version(self) -> str:
        """Name exactly these words, so a yes can't cover others."""
        words = f"{self.title}\n{self.body}"
        return hashlib.sha256(words.encode()).hexdigest()[:12]


def show(client: Client, repo: str, number: int) -> Shown:
    """Read a finding that waits for a yes.

    Raises:
        FindingError: It isn't one, or it's closed.
        HelperError: GitHub failed.
    """
    issue = read_issue(client, repo, number)
    body = issue.get("body") or ""
    marked = MARKED.search(body)
    if not marked or not is_trusted(issue):
        raise FindingError(f"#{number} isn't something a scan filed.")
    if issue["state"] != "open":
        raise FindingError(f"#{number} is closed, so nothing waits for a yes.")
    words = MARKED.sub("", body).strip()
    return Shown(number, issue["title"], words, marked[1])


def approve(
    client: Client, repo: str, number: int, version: str, yes: Yes
) -> dict[str, Any]:
    """Turn a finding into work, after the person's yes to exactly these words.

    Raises:
        FindingError: It changed after it was shown.
        HelperError: GitHub failed.
    """
    shown = show(client, repo, number)
    if shown.version != version:
        raise FindingError(
            f"#{number} changed after it was shown. Show it and ask again."
        )
    # What stands under the last line is about waiting for this yes.
    words = shown.body.rpartition("\n---\n")[0] or shown.body
    body = WORK.format(number=number, body=words.strip(), message=yes.message)
    content = {"title": shown.title, "body": body, "labels": []}
    work = create_issue(client, repo, content, f"finding-{shown.finding}")
    done = {"state": "closed", "state_reason": "completed"}
    edit_issue(client, repo, number, done)
    return work


def needs_no_yes(
    client: Client, repo: str, wanted: tuple[int, str], fetch: Fetch, now: datetime
) -> list[Update]:
    """Return what a pull request updates, when that may go ahead without a yes.

    Args:
        client: Sends the requests to GitHub.
        repo: The repo as owner/name.
        wanted: The pull request's number and the exact commit.
        fetch: Asks a package registry.
        now: The time, to tell how old a version is.

    Raises:
        MoreThanAVersionError: It has to wait for the person, and why.
        NoAnswerError: A registry can't be asked, so nothing was decided.
        HelperError: GitHub failed.
    """
    updates = _read_updates(client, repo, *wanted)
    if problems := [
        problem for each in updates for problem in _why_not(each, fetch, now)
    ]:
        raise MoreThanAVersionError(" ".join(problems))
    return updates


def _read_updates(client: Client, repo: str, number: int, commit: str) -> list[Update]:
    """Return every update in a pull request that holds nothing else."""
    pull = client.request("GET", f"/repos/{repo}/pulls/{number}")
    sides = pick(pull, "head", "base").values()
    head, base = (pick(side, "sha", "repo") for side in sides)
    if head["sha"] != commit:
        raise MoreThanAVersionError(f"#{number} isn't at that commit any more")
    if (head["repo"] or {}).get("full_name") != base["repo"]["full_name"]:
        raise MoreThanAVersionError(f"#{number} comes from someone else's copy")
    path = f"/repos/{repo}/compare/{base['sha']}...{commit}"
    change = pick(client.request("GET", path), "files", "merge_base_commit")
    if len(change["files"]) >= MOST_FILES:
        raise MoreThanAVersionError(f"#{number} changes too many files to look at")
    start = change["merge_base_commit"]["sha"]
    found: set[Update] = set()
    for file in change["files"]:
        name = file["filename"]
        if file["status"] != "modified":
            raise MoreThanAVersionError(f"{name} was {file['status']}")
        before, after = (
            _read(client, repo, name, version) for version in (start, commit)
        )
        found |= find_updates(name, before, after)
    if not found:
        raise MoreThanAVersionError(f"#{number} changes nothing")
    return sorted(found, key=lambda each: (each.name, each.old))


def _read(client: Client, repo: str, name: str, commit: str) -> str:
    """Return a file as it was at one commit."""
    address = f"/repos/{repo}/contents/{escape(name)}?ref={commit}"
    return bytes_on_github(client, address).decode("utf-8", errors="replace")


def _why_not(update: Update, fetch: Fetch, now: datetime) -> Iterator[str]:
    """Say why an update can't go ahead by itself, if it can't."""
    registry = REGISTRIES[update.registry]
    label = f"{update.name} {update.new}"
    wanted = Wanted(update.registry, update.name, update.new, replaces=update.old)
    if not check(wanted, fetch, now).passed:
        yield f"{label} doesn't pass the check for new packages."
    elif not registry.fixes(update.name, update.new, update.old, fetch):
        yield f"{registry.label} doesn't name {label} as the fix for a warning."
