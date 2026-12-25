"""Read the skills in one of the owner's repos, and put new versions on a branch.

Everything goes over GitHub's REST addresses, so no clone is needed. A branch only
ever gets one more commit. Nothing is forced, and the main branch is never written.
"""

import base64
from collections.abc import Mapping
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any
from urllib.parse import quote as escape

from goblin.github.client import Client, GitHubError, HelperError, pick
from sync_skills import SOURCE_FOLDER

IS_PRIVATE = "It's private, and the list is public. Take it off."
IS_ARCHIVED = "It's archived, so nobody can change it. Take it off."
IS_OPEN = (
    "The key could push straight to its {} branch. Lock that first, with the steps in "
    "docs/skill-updates.md, at https://github.com/{}/settings/rules."
)
TOO_MANY = "It has more files than GitHub lists at once."
WRONG_FILE = "GitHub saved a file that isn't the one it was sent."


class TargetError(HelperError):
    """This repo gets no update. The message says why."""


@dataclass(frozen=True)
class File:
    """A file as git knows it: its mode, and the hash of what's in it."""

    mode: str
    blob: str


@dataclass(frozen=True)
class Snapshot:
    """One commit of a repo, with its skills: files and folders by path."""

    commit: str
    tree: str
    files: dict[str, File]
    folders: dict[str, str]


@dataclass(frozen=True)
class Target:
    """One of the owner's repos, and the way to reach it."""

    client: Client
    repo: str

    def ask(self, path: str) -> Any:
        """Read something inside the repo."""
        return self.client.request("GET", f"/repos/{self.repo}{path}")

    def send(self, method: str, path: str, body: object) -> Any:
        """Change something inside the repo."""
        return self.client.request(method, f"/repos/{self.repo}{path}", body)

    def find_main_branch(self) -> str:
        """Return the main branch, and refuse a repo that shouldn't be listed.

        It can be renamed, given away or made private after it went on the list.
        """
        facts = pick(self.ask(""), "full_name", "private", "archived", "default_branch")
        if facts["full_name"].lower() != self.repo.lower():
            raise TargetError(f"It's {facts['full_name']} now. Change the list.")
        if facts["private"]:
            raise TargetError(IS_PRIVATE)
        if facts["archived"]:
            raise TargetError(IS_ARCHIVED)
        return str(facts["default_branch"])

    def check_lock(self, branch: str) -> None:
        """Refuse a branch that this key could change without a pull request.

        A key that may write a branch may write all of them, so only the repo's own
        rules can keep it away from this one.
        """
        rules = self.ask(f"/rules/branches/{escape(branch, safe='')}")
        parts = [pick(rule, "type", "ruleset_id") for rule in rules]
        if not any(
            part["type"] == "pull_request" and self.is_held(part["ruleset_id"])
            for part in parts
        ):
            raise TargetError(IS_OPEN.format(branch, self.repo))

    def is_held(self, ruleset: int) -> bool:
        """Say whether this key can never set these rules aside.

        GitHub can keep an organization's rules to itself. Those might let the key
        through, so they don't count.
        """
        try:
            rules = self.ask(f"/rulesets/{ruleset}")
        except GitHubError as error:
            if error.status == HTTPStatus.NOT_FOUND:
                return False
            raise
        return bool(rules.get("current_user_can_bypass") == "never")

    def take_snapshot(self, branch: str) -> Snapshot:
        """Return the skills on a branch.

        Raises:
            GitHubError: There's no such branch, or GitHub failed.
            TargetError: The repo has more files than GitHub lists at once.
        """
        found = self.ask(f"/branches/{escape(branch, safe='')}")
        commit = pick(pick(found, "commit")["commit"], "sha", "commit")
        tree = pick(commit["commit"], "tree")["tree"]["sha"]
        listing = pick(self.ask(f"/git/trees/{tree}?recursive=1"), "tree", "truncated")
        if listing["truncated"]:
            raise TargetError(TOO_MANY)
        skills = [
            entry
            for entry in listing["tree"]
            if entry["path"].startswith(f"{SOURCE_FOLDER}/")
        ]
        files, folders = {}, {}
        for entry in skills:
            if entry["type"] == "tree":
                folders[entry["path"]] = entry["sha"]
            else:
                files[entry["path"]] = File(entry["mode"], entry["sha"])
        return Snapshot(commit["sha"], tree, files, folders)

    def find_branch(self, branch: str) -> Snapshot | None:
        """Return the skills on a branch, or None when there's no such branch."""
        try:
            return self.take_snapshot(branch)
        except GitHubError as error:
            if error.status == HTTPStatus.NOT_FOUND:
                return None
            raise

    def add_commit(
        self,
        base: Snapshot,
        files: Mapping[str, File | None],
        contents: Mapping[str, bytes],
        message: str,
    ) -> str:
        """Write a commit on top of another one. No branch moves yet.

        Args:
            base: The commit to build on.
            files: Each file that changes, by path. None removes it. With no
                files at all, it's an empty commit.
            contents: What's in each file that isn't removed, by its hash.
            message: The commit's message.
        """
        for blob, content in contents.items():
            self.save_file(blob, content)
        entries = [
            {
                "path": path,
                "mode": (file or base.files[path]).mode,
                "type": "blob",
                "sha": file.blob if file else None,
            }
            for path, file in files.items()
        ]
        tree = {"sha": base.tree}
        if entries:
            changes = {"base_tree": base.tree, "tree": entries}
            tree = self.send("POST", "/git/trees", changes)
        content_of_commit = {
            "message": message,
            "tree": pick(tree, "sha")["sha"],
            "parents": [base.commit],
        }
        made = self.send("POST", "/git/commits", content_of_commit)
        return str(pick(made, "sha")["sha"])

    def read_file(self, blob: str) -> bytes:
        """Return what's in one file, by its hash."""
        return base64.b64decode(
            pick(self.ask(f"/git/blobs/{blob}"), "content")["content"]
        )

    def save_file(self, blob: str, content: bytes) -> None:
        """Hand over what's in one file, and check that it arrived unchanged."""
        packed = {"content": base64.b64encode(content).decode(), "encoding": "base64"}
        if pick(self.send("POST", "/git/blobs", packed), "sha")["sha"] != blob:
            raise TargetError(WRONG_FILE)

    def move_branch(self, branch: str, commit: str, *, exists: bool) -> None:
        """Point a branch at a commit that builds on it, or make the branch."""
        if exists:
            change = {"sha": commit, "force": False}
            self.send("PATCH", f"/git/refs/heads/{escape(branch)}", change)
        else:
            made = {"ref": f"refs/heads/{branch}", "sha": commit}
            self.send("POST", "/git/refs", made)
