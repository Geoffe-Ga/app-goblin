"""Offer the newest skills to each repo on the list, in one pull request each.

    export PYTHONPATH=plugin/scripts:scripts
    python3 -m skill_updates.open_updates           say what would be offered
    python3 -m skill_updates.open_updates --send    open the pull requests

It needs a key in GH_TOKEN, and docs/skill-updates.md says how to make one. A repo
whose main branch that key could push to is left alone.

A repo has at most one of these pull requests open. When the source changes again,
that one gets another commit and a new description. Once somebody closes it, the
versions in it aren't offered again. A skill that the repo edited itself is never
changed. Its pull request shows both versions, and names each file that needs a
decision.
"""

import argparse
import hashlib
import os
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote as escape

from goblin.github.client import API, Client, HelperError
from goblin.github.pages import read_all
from goblin.github.pulls import open_pull
from sync_skills import ROOT, SOURCE_FOLDER, SyncError, read_lock

from .merge import Sides, show_edits
from .repos import REPOS, Listed, read_repos
from .target import Snapshot, Target
from .versions import Source, Update, find_updates, list_files, open_source, read_blob

BRANCHES = "skill-updates/"
MARK = "<!-- goblin:skill-update "
OPENING = "These skills differ from the newest ones at their [source]({})."
KEPT = (
    "**{name}** was edited in this repo, so all of it stays as it is. "
    "The source's version differs in {changed}. To take that one, copy its files over "
    "yours on this branch. To keep yours, change nothing."
)
CLOSING = (
    "Nothing outside `.claude/skills` changes. Merge this to take the new versions. "
    "Close it to keep the ones you have, and you won't be offered these again."
)
SETTLED = (
    "Merge or close this once you've decided. You won't be asked about these versions "
    "again."
)


@dataclass(frozen=True)
class Offer:
    """What a pull request holds, and what it says."""

    updates: list[Update]
    title: str
    body: str


def mark(update: Update) -> str:
    """Return the hidden line that says exactly which version was offered."""
    return f"{MARK}{update.name} {update.version} -->"


def write_title(updates: list[Update]) -> str:
    """Name the skill, or count them."""
    is_choice = all(update.edited for update in updates)
    if len(updates) == 1:
        name = updates[0].name
        if is_choice:
            return f"chore(skills): choose between two versions of {name}"
        return f"chore(skills): update {name} from its source"
    if is_choice:
        return f"chore(skills): choose between two versions of {len(updates)} skills"
    return f"chore(skills): update {len(updates)} skills from their source"


def write_body(updates: list[Update], edits: list[Sides], address: str) -> str:
    """Say what changes in each skill, in the words of the source's commits."""
    parts = ["\n".join(map(mark, updates)), OPENING.format(address)]
    for update in updates:
        if not update.edited:
            lines = [f"**{update.name}**: {', '.join(update.notes)}"]
            if update.subjects:
                lines += ["", *(f"- {subject}" for subject in update.subjects)]
            parts.append("\n".join(lines))
    if edits:
        parts.append("## For you to decide")
    for update in updates:
        if update.edited:
            changed = ", ".join(update.notes)
            parts.append(KEPT.format(name=update.name, changed=changed))
    closing = SETTLED if all(update.edited for update in updates) else CLOSING
    return "\n\n".join([*parts, *show_edits(edits), closing])


def read_edits(
    target: Target, source: Source, trunk: Snapshot, updates: list[Update]
) -> list[Sides]:
    """Fetch both versions of every file that the repo edited itself."""
    edits = []
    for path in (path for update in updates for path in update.edited):
        newest = list_files(source, path.split("/")[2]).get(path)
        place = f"/{escape(path)}"
        sides = Sides(
            name=path.removeprefix(f"{SOURCE_FOLDER}/"),
            yours=target.read_file(trunk.files[path].blob),
            theirs=read_blob(source, newest.blob) if newest else None,
            your_address=f"https://github.com/{target.repo}/blob/{trunk.commit}{place}",
            their_address=f"{source.address}/blob/{source.commit}{place}",
        )
        edits.append(sides)
    return edits


def list_ours(target: Target) -> list[Any]:
    """Return every pull request that came from here, open or not."""
    path = f"/repos/{target.repo}/pulls"
    return [
        pull
        for pull in read_all(target.client, path, state="all")
        if pull["head"]["ref"].startswith(BRANCHES) and is_inside(pull, target.repo)
    ]


def is_inside(pull: Any, repo: str) -> bool:
    """Say whether a branch is the repo's own. A fork can borrow its name."""
    origin = (pull["head"]["repo"] or {}).get("full_name") or ""
    return str(origin).lower() == repo.lower()


def read_marks(pull: Any) -> set[str]:
    """Return the hidden lines in a pull request's description."""
    return {line for line in (pull["body"] or "").splitlines() if line.startswith(MARK)}


def was_turned_down(update: Update, pulls: Iterable[Any]) -> bool:
    """Say whether somebody closed a pull request that offered this version.

    A merged one counts only for a skill that the repo edited, because that was a
    choice to keep the edit. For any other skill, the source went back to a version.
    """
    return any(
        pull["state"] != "open"
        and (update.edited or not pull["merged_at"])
        and mark(update) in read_marks(pull)
        for pull in pulls
    )


def name_branch(updates: list[Update], trunk: Snapshot) -> str:
    """Name a branch after what it offers and what it starts from.

    So a run that broke off finds its branch again, and one that's left over from a
    finished pull request is never used twice.
    """
    offered = "\n".join([trunk.commit, *map(mark, updates)]).encode()
    return BRANCHES + hashlib.sha256(offered).hexdigest()[:12]


def fill_branch(
    target: Target, source: Source, branch: str, trunk: Snapshot, offer: Offer
) -> bool:
    """Put what's offered on a branch, in one commit, if it isn't there yet.

    A branch that's there is built on, so nothing that somebody added is lost. A new
    one always gets a commit, because GitHub opens no pull request without one.
    """
    there = target.find_branch(branch)
    base = there or trunk
    names = [update.name for update in offer.updates]
    files = {
        path: file
        for update in find_updates(source, base, names)
        for path, file in update.files.items()
    }
    if there and not files:
        return False
    contents = {
        file.blob: read_blob(source, file.blob) for file in files.values() if file
    }
    commit = target.add_commit(base, files, contents, offer.title)
    target.move_branch(branch, commit, exists=there is not None)
    return True


def send_offer(
    target: Target, source: Source, trunk: Snapshot, offer: Offer, pull: Any
) -> str:
    """Open the pull request, or bring the open one up to date."""
    branch = pull["head"]["ref"] if pull else name_branch(offer.updates, trunk)
    is_new = fill_branch(target, source, branch, trunk, offer)
    words = {"title": offer.title, "body": offer.body}
    if not pull:
        content = words | {"head": branch, "base": None, "draft": False}
        opened = open_pull(target.client, target.repo, content)
        return f"opened pull request #{opened['number']}"
    # The words may have been edited by hand, so they only change with the offer.
    if read_marks(pull) != set(map(mark, offer.updates)):
        target.send("PATCH", f"/pulls/{pull['number']}", words)
        is_new = True
    return f"{'updated' if is_new else 'left'} pull request #{pull['number']}"


def serve(target: Target, source: Source, skills: Iterable[str], *, send: bool) -> str:
    """Offer one repo what's new for it, and say what was done."""
    main_branch = target.find_main_branch()
    target.check_lock(main_branch)
    trunk = target.take_snapshot(main_branch)
    pulls = list_ours(target)
    updates = [
        update
        for update in find_updates(source, trunk, skills)
        if not was_turned_down(update, pulls)
    ]
    if not updates:
        return "nothing new to offer."
    names = ", ".join(update.name for update in updates)
    if not send:
        return f"would offer {names}."
    edits = read_edits(target, source, trunk, updates)
    body = write_body(updates, edits, source.address)
    offer = Offer(updates, write_title(updates), body)
    pull = next((pull for pull in pulls if pull["state"] == "open"), None)
    return f"{send_offer(target, source, trunk, offer, pull)} with {names}."


def serve_all(
    client: Client, source: Source, repos: list[Listed], *, send: bool
) -> int:
    """Serve every repo, even when one of them can't be, and count those."""
    failed = 0
    for listed in repos:
        target = Target(client, listed.repo)
        try:
            print(f"{listed.repo}: {serve(target, source, listed.skills, send=send)}")
        except (HelperError, SyncError) as error:
            print(f"{listed.repo}: {error}", file=sys.stderr)
            failed += 1
    return failed


def main(
    arguments: list[str] | None = None,
    root: Path = ROOT,
    api: str = API,
    listing: Path = REPOS,
) -> int:
    """Serve every repo on the list, and fail if one couldn't be."""
    parser = argparse.ArgumentParser(description="Offer the newest skills.")
    parser.add_argument("--send", action="store_true", help="open the pull requests")
    parser.add_argument("--source", help="read a local clone in place of GitHub")
    options = parser.parse_args(arguments)
    try:
        lock = read_lock(root / "plugin" / "skills.lock.json")
        repos = read_repos(lock, listing)
        if not repos:
            print("No repo has asked for updates.")
            return 0
        key = os.environ.get("GH_TOKEN")
        if not key:
            print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
            return 1
        with open_source(options.source or lock.source, lock.source) as source:
            failed = serve_all(Client(key, api), source, repos, send=options.send)
    except (HelperError, SyncError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
