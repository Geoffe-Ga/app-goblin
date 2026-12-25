"""A pretend GitHub whose repos are real ones, kept on this computer by git."""

import base64
import re
import subprocess  # nosec B404 - runs git on repos made here
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from tests.github.fake import Answer, Received

SKILLS = ".claude/skills"
MISSING = Answer(404, {"message": "Not Found"})
LOCK = ("pull_request", "never")
# Stands for rules that GitHub names and won't show.
HIDDEN = "hidden"
# Answers one request, given the parts of the address that vary.
Act = Callable[..., Answer]


@dataclass
class FakeTarget:
    """One repo. Its branches are git's, and its pull requests are kept here."""

    name: str
    folder: Path
    pulls: list[dict[str, Any]] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)
    # Each rule on the main branch, and whether the key may set it aside.
    rules: list[tuple[str, str]] = field(default_factory=lambda: [LOCK])

    def git(self, *args: str, given: bytes = b"") -> str:
        """Run git in the repo, and return what it says as text."""
        return self.run(*args, given=given).decode().strip()

    def run(self, *args: str, given: bytes = b"") -> bytes:
        """Run git in the repo, untouched by the settings of this computer."""
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        plain = ["-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]
        result = subprocess.run(  # nosec B603 B607 - fixed command
            ["git", "-C", str(self.folder), *identity, *plain, *args],
            input=given,
            capture_output=True,
            check=True,
        )
        return result.stdout

    def start(self, files: dict[str, bytes]) -> None:
        """Make the repo, with these files on its main branch."""
        self.folder.mkdir()
        self.git("init", "--quiet", "--initial-branch=main")
        self.save(files)

    def save(self, files: dict[str, bytes], branch: str = "main") -> None:
        """Commit these files to a branch, the way a person would."""
        parent = self.find(branch)
        self.git("read-tree", *([parent] if parent else ["--empty"]))
        for path, content in files.items():
            blob = self.git("hash-object", "-w", "--stdin", given=content)
            mode = "100755" if path.endswith(".sh") else "100644"
            self.git("update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}")
        after = ["-p", parent] if parent else []
        tree = self.git("write-tree")
        commit = self.git("commit-tree", tree, *after, "-m", "by hand")
        self.git("update-ref", f"refs/heads/{branch}", commit)

    def find(self, branch: str) -> str:
        """Return a branch's newest commit, or nothing."""
        ref = f"--format=%(objectname) refs/heads/{branch}"
        return self.git("for-each-ref", *ref.split(" ", 1))

    def read(self, branch: str, path: str) -> str:
        """Return what one file on a branch says."""
        return self.git("show", f"{branch}:{path}")

    def offer(self) -> tuple[dict[str, Any], str]:
        """Return the only pull request, and its branch."""
        (pull,) = self.pulls
        return pull, pull["head"]["ref"]

    def answer(self, method: str, path: str, query: str, sent: Any) -> Answer:
        """Do what was asked, or say that there's nothing here."""
        routes: dict[tuple[str, str], Act] = {
            ("GET", ""): self._describe,
            ("GET", "/branches/(.+)"): self._branch,
            ("GET", "/rules/branches/main"): self._rules,
            ("GET", r"/rulesets/(\d+)"): self._ruleset,
            ("GET", "/git/trees/([0-9a-f]{40})"): self._tree,
            ("GET", "/git/blobs/([0-9a-f]{40})"): self._blob,
            ("GET", "/pulls"): lambda: self._list(query),
            ("POST", "/pulls"): lambda: self._open(sent),
            ("PATCH", r"/pulls/(\d+)"): lambda number: self._edit(number, sent),
            ("POST", "/git/blobs"): lambda: self._save_blob(sent),
            ("POST", "/git/trees"): lambda: self._save_tree(sent),
            ("POST", "/git/commits"): lambda: self._save_commit(sent),
            ("POST", "/git/refs"): lambda: self._make_ref(sent),
            ("PATCH", "/git/refs/heads/(.+)"): lambda ref: self._move_ref(ref, sent),
        }
        for (wanted, pattern), act in routes.items():
            if method == wanted and (found := re.fullmatch(pattern, path)):
                return act(*found.groups())
        return MISSING

    def _describe(self) -> Answer:
        facts = {
            "full_name": self.name,
            "private": False,
            "archived": False,
            "default_branch": "main",
        }
        return Answer(body=facts | self.facts)

    def _branch(self, name: str) -> Answer:
        commit = self.find(name)
        if not commit:
            return MISSING
        tree = {"sha": self.git("rev-parse", f"{commit}^{{tree}}")}
        return Answer(body={"commit": {"sha": commit, "commit": {"tree": tree}}})

    def _rules(self) -> Answer:
        kinds = enumerate(kind for kind, _ in self.rules)
        rules = [{"type": kind, "ruleset_id": number} for number, kind in kinds]
        return Answer(body=rules)

    def _ruleset(self, number: str) -> Answer:
        _, may_bypass = self.rules[int(number)]
        if may_bypass == HIDDEN:
            return MISSING
        return Answer(body={"current_user_can_bypass": may_bypass})

    def _tree(self, tree: str) -> Answer:
        listing = self.git("ls-tree", "-r", "-t", tree).splitlines()
        entries = []
        for line in listing:
            details, path = line.split("\t")
            mode, kind, sha = details.split()
            entries.append({"path": path, "mode": mode, "type": kind, "sha": sha})
        cut = self.facts.get("cut", False)
        return Answer(body={"sha": tree, "tree": entries, "truncated": cut})

    def _blob(self, sha: str) -> Answer:
        """Send a file the way GitHub does, with line breaks inside."""
        raw = self.run("cat-file", "blob", sha)
        return Answer(body={"content": base64.encodebytes(raw).decode()})

    def _list(self, query: str) -> Answer:
        asked = parse_qs(query)
        if asked["page"] != ["1"]:
            return Answer(body=[])
        kept = [
            pull
            for pull in reversed(self.pulls)
            if asked["state"] in (["all"], [pull["state"]])
        ]
        return Answer(body=kept)

    def _open(self, sent: dict[str, Any]) -> Answer:
        ahead = f"{sent['base']}..{sent['head']}"
        if self.git("rev-list", "--count", ahead) == "0":
            reason = f"No commits between {sent['base']} and {sent['head']}"
            return Answer(422, {"message": reason})
        self.add_pull(sent["head"], title=sent["title"], body=sent["body"])
        return Answer(201, self.pulls[-1])

    def add_pull(self, branch: str, **changes: Any) -> dict[str, Any]:
        """Keep a pull request from a branch of this repo."""
        number = len(self.pulls) + 1
        pull = {
            "id": 100 + number,
            "number": number,
            "title": "Work",
            "body": None,
            "state": "open",
            "draft": False,
            "user": {"login": "o"},
            "head": {"ref": branch, "sha": "", "repo": {"full_name": self.name}},
            "base": {"ref": "main"},
            "merged_at": None,
            "html_url": f"https://github.com/{self.name}/pull/{number}",
        }
        self.pulls.append(pull | changes)
        return self.pulls[-1]

    def _edit(self, number: str, sent: dict[str, Any]) -> Answer:
        self.pulls[int(number) - 1] |= sent
        return Answer(body=self.pulls[int(number) - 1])

    def _save_blob(self, sent: dict[str, Any]) -> Answer:
        assert sent["encoding"] == "base64"
        content = base64.b64decode(sent["content"])
        sha = self.git("hash-object", "-w", "--stdin", given=content)
        return Answer(201, {"sha": self.facts.get("blob", sha)})

    def _save_tree(self, sent: dict[str, Any]) -> Answer:
        self.git("read-tree", sent["base_tree"])
        for entry in sent["tree"]:
            assert entry["type"] == "blob"
            if entry["sha"]:
                place = f"{entry['mode']},{entry['sha']},{entry['path']}"
                self.git("update-index", "--add", "--cacheinfo", place)
            else:
                self.git("update-index", "--force-remove", entry["path"])
        return Answer(201, {"sha": self.git("write-tree")})

    def _save_commit(self, sent: dict[str, Any]) -> Answer:
        (parent,) = sent["parents"]
        words = ["-m", sent["message"]]
        commit = self.git("commit-tree", sent["tree"], "-p", parent, *words)
        return Answer(201, {"sha": commit})

    def _make_ref(self, sent: dict[str, Any]) -> Answer:
        branch = sent["ref"].removeprefix("refs/heads/")
        if self.find(branch):
            return Answer(422, {"message": "Reference already exists"})
        self.git("update-ref", sent["ref"], sent["sha"])
        return Answer(201, {})

    def _move_ref(self, branch: str, sent: dict[str, Any]) -> Answer:
        assert sent["force"] is False
        assert branch != "main"
        # Fails when the commit doesn't build on the branch.
        self.git("merge-base", "--is-ancestor", branch, sent["sha"])
        self.git("update-ref", f"refs/heads/{branch}", sent["sha"])
        return Answer(body={})


@dataclass
class FakeHub:
    """Every repo of the pretend GitHub. Its answer takes the place of the fake's."""

    folder: Path
    repos: dict[str, FakeTarget] = field(default_factory=dict)
    received: list[Received] = field(default_factory=list)

    def add(self, name: str, files: dict[str, bytes]) -> FakeTarget:
        """Make a repo that holds these files."""
        target = FakeTarget(name, self.folder / name.replace("/", "-"))
        target.start(files)
        self.repos[name] = target
        return target

    def changes(self) -> list[str]:
        """Return the address of every request that wasn't only a question."""
        return [each.path for each in self.received if each.method != "GET"]

    def answer(self, request: Received) -> Answer:
        """Pass a request on to the repo that it names."""
        self.received.append(request)
        address = urlsplit(request.path)
        for name, target in self.repos.items():
            start = f"/repos/{name}"
            if address.path == start or address.path.startswith(f"{start}/"):
                inner = unquote(address.path.removeprefix(start))
                return target.answer(request.method, inner, address.query, request.body)
        return MISSING
