"""A pretend repo that keeps its issues, labels and sub-issues like GitHub does."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from goblin.state.planning_files import git_hash

from tests.github.fake import Answer, FakeGitHub, Received, issue

REPO = "/repos/o/r"
ONE = r"/issues/(\d+)"
CHILDREN = rf"{ONE}/sub_issues"
FACTS = {"full_name": "o/r", "default_branch": "main", "private": False}
PLANNED = ("EPIC.md", "RISKS.md", "epic.json")

# Answers one request, given the parts of the address that vary.
Act = Callable[..., Answer]


@dataclass
class FakeRepo:
    """Repo o/r. Its answer method takes the place of the pretend GitHub's."""

    fake: FakeGitHub
    issues: list[dict[str, Any]] = field(default_factory=list)
    labels: dict[str, dict[str, Any]] = field(default_factory=dict)
    children: dict[int, list[int]] = field(default_factory=dict)
    # Its files on the main branch, with git's hash of each one.
    files: dict[str, str] = field(default_factory=dict)
    # GitHub fails from this change on.
    fails_after: int | None = None
    has_sub_issues: bool = True

    def hold(self, app: Path) -> None:
        """Merge the plan into the main branch."""
        for name in PLANNED:
            path = f"docs/goblin/{name}"
            self.files[path] = git_hash((app / path).read_bytes())

    def add(self, body: str, **changes: Any) -> dict[str, Any]:
        """Keep one more issue."""
        number = len(self.issues) + 1
        self.issues.append(issue(number, body=body) | changes)
        return self.issues[-1]

    def carrying(self, name: str) -> dict[str, Any]:
        """Find the issue with this ID."""
        line = f"<!-- goblin:{name} -->"
        (found,) = (each for each in self.issues if each["body"].startswith(line))
        return found

    def answer(self, request: Received) -> Answer:
        """Do what was asked, and remember it."""
        self.fake.received.append(request)
        if request.method != "GET" and len(self.fake.changes()) - 1 == self.fails_after:
            return Answer(502, {"message": "Try later"})
        path, _, query = request.path.partition("?")
        is_first = "page=1" in query.split("&") or not query
        sent = request.body
        routes: dict[tuple[str, str], Act] = {
            ("GET", ""): lambda: Answer(body=FACTS),
            ("GET", "/git/trees/HEAD"): self._tree,
            ("GET", "/issues"): lambda: Answer(body=self._all() if is_first else []),
            ("POST", "/issues"): lambda: self._create(sent),
            ("GET", ONE): lambda n: Answer(body=self.issues[int(n) - 1]),
            ("PATCH", ONE): lambda n: self._edit(int(n), sent),
            ("GET", CHILDREN): lambda n: self._listed(int(n), is_first),
            ("POST", CHILDREN): lambda n: self._link(int(n), sent),
            ("PATCH", f"{CHILDREN}/priority"): lambda n: self._move(int(n), sent),
            ("POST", "/labels"): lambda: self._label(sent),
            ("GET", "/labels/(.+)"): self._find_label,
        }
        for (method, pattern), act in routes.items():
            found = re.fullmatch(pattern, path.removeprefix(REPO))
            if found and method == request.method:
                return act(*found.groups())
        return Answer(404, {"message": "Not Found"})

    def _all(self) -> list[dict[str, Any]]:
        """List every issue. GitHub says there how many each epic holds."""
        return [
            (
                each | {"sub_issues_summary": {"total": len(self.children[number])}}
                if (number := each["number"]) in self.children
                else each
            )
            for each in self.issues
        ]

    def _tree(self) -> Answer:
        tree = [
            {"path": path, "type": "blob", "sha": sha}
            for path, sha in self.files.items()
        ]
        return Answer(body={"tree": tree})

    def _create(self, content: dict[str, Any]) -> Answer:
        labels = [{"name": name} for name in content["labels"]]
        made = self.add(content["body"], title=content["title"], labels=labels)
        return Answer(201, made)

    def _edit(self, number: int, changes: dict[str, Any]) -> Answer:
        if "labels" in changes:
            named = [{"name": name} for name in changes["labels"]]
            changes = changes | {"labels": named}
        self.issues[number - 1] |= changes
        return Answer(body=self.issues[number - 1])

    def _listed(self, epic: int, first: bool) -> Answer:
        if not self.has_sub_issues:
            return Answer(404, {"message": "Not Found"})
        held = self.children.get(epic, []) if first else []
        return Answer(body=[self.issues[number - 1] for number in held])

    def _link(self, epic: int, wanted: dict[str, int]) -> Answer:
        self.children.setdefault(epic, []).append(wanted["sub_issue_id"] - 9000)
        return Answer(201, self.issues[epic - 1])

    def _move(self, epic: int, wanted: dict[str, int]) -> Answer:
        held = self.children[epic]
        child = wanted["sub_issue_id"] - 9000
        held.remove(child)
        after = "after_id" in wanted
        beside = wanted["after_id" if after else "before_id"] - 9000
        held.insert(held.index(beside) + after, child)
        return Answer(body=self.issues[epic - 1])

    def _label(self, label: dict[str, Any]) -> Answer:
        self.labels[label["name"]] = label
        return Answer(201, label)

    def _find_label(self, name: str) -> Answer:
        found = self.labels.get(name.replace("%3A", ":"))
        return Answer(body=found) if found else Answer(404, {"message": "Not Found"})
