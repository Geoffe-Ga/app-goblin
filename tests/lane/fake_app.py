"""A pretend app on GitHub, with pull requests, checks and a reviewer."""

import base64
import re
from dataclasses import dataclass, field
from typing import Any

from goblin.gate.rules import CLOSES

from tests.epic.fake_repo import REPO, FakeRepo
from tests.gate.test_rules import ON_PULLS, check_run
from tests.github.fake import Answer, Received
from tests.review.test_trust import comment as verdict
from tests.review.test_trust import run
from tests.safety.test_secrets import Repo

MAIN = "c0" * 20
OWNER = {"login": "o", "type": "User"}
WORKFLOW = ".github/workflows/ci.yml"
CHECKED = "2026-01-01T00:00:00Z"


@dataclass
class Pull:
    """One pull request, and what GitHub and the reviewer say about it."""

    number: int
    title: str
    body: str
    branch: str
    commit: str
    checks: list[dict[str, Any]] = field(default_factory=list)
    review: str | None = None
    patch: str = "+BLUE = 2"
    file: str = "app/colors.py"
    comments: list[dict[str, Any]] = field(default_factory=list)
    changes: dict[str, Any] = field(default_factory=dict)

    def sent(self) -> dict[str, Any]:
        """Return it as GitHub sends it."""
        return {
            "id": 500 + self.number,
            "number": self.number,
            "title": self.title,
            "body": self.body,
            "state": "open",
            "draft": False,
            "merged_at": None,
            "merge_commit_sha": None,
            "labels": [],
            "mergeable": True,
            "changed_files": 1,
            "user": OWNER,
            "author_association": "OWNER",
            "head": {
                "ref": self.branch,
                "sha": self.commit,
                "repo": {"full_name": "o/r"},
            },
            "base": {"ref": "main"},
            "html_url": f"https://github.com/o/r/pull/{self.number}",
        } | self.changes

    @property
    def is_checked(self) -> bool:
        """Say whether every check has finished."""
        return bool(self.checks) and all(each["conclusion"] for each in self.checks)

    def pass_checks(self, review: str | None = "LGTM") -> None:
        """Let every check pass, and the reviewer give its verdict."""
        self.checks = [check_run("Tests")]
        self.review = review


@dataclass
class FakeApp(FakeRepo):
    """Repo o/r with its pull requests. Numbers 101 and up belong to those."""

    pulls: list[Pull] = field(default_factory=list)
    main_checks: list[dict[str, Any]] = field(default_factory=list)
    has_checks: bool = True
    has_reviewer: bool = True
    # Where the branches are, for the tests that push for real.
    origin: Repo | None = None

    def pull(self, issue: int, **changes: Any) -> Pull:
        """Put a pull request there that builds an issue."""
        return self._add("Make it blue", f"Closes #{issue}", f"lane/{issue}", changes)

    def _add(self, title: str, body: str, branch: str, changes: dict[str, Any]) -> Pull:
        number = 101 + len(self.pulls)
        made = Pull(number, title, body, branch, f"{number:040x}", changes=changes)
        self.pulls.append(made)
        return made

    def answer(self, request: Received) -> Answer:
        """Answer about pull requests, and leave the rest to the repo."""
        path, _, query = request.path.partition("?")
        inner = path.removeprefix(REPO)
        if (request.method, inner) == ("POST", "/pulls"):
            answer = self._open(request.body)
        elif found := re.fullmatch(r"/pulls/(\d+)(/\w+)?", inner):
            answer = self._one(request, self._find(int(found[1])), found[2] or "")
        elif request.method == "GET" and (listed := self._list(inner, query)):
            answer = listed
        else:
            return super().answer(request)
        self.fake.received.append(request)
        return answer

    def _find(self, number: int) -> Pull:
        return next(pull for pull in self.pulls if pull.number == number)

    def _at(self, commit: str) -> Pull | None:
        return next((pull for pull in self.pulls if pull.commit == commit), None)

    def _open(self, content: dict[str, Any]) -> Answer:
        made = self._add(content["title"], content["body"], content["head"], {})
        return Answer(201, made.sent())

    def _one(self, request: Received, pull: Pull, part: str) -> Answer:
        """Answer about one pull request, or merge it."""
        if part == "/merge":
            return self._merge(pull, request.body["sha"])
        is_first = request.path.endswith("page=1")
        file = {
            "filename": pull.file,
            "status": "modified",
            "sha": "ab" * 20,
            "additions": 1,
            "deletions": 0,
            "patch": f"@@ -1 +1 @@\n{pull.patch}",
        }
        body: dict[str, Any] = {
            "": pull.sent(),
            "/files": [file] if is_first else [],
            "/comments": pull.comments if is_first else [],
        }
        return Answer(body=body[part])

    def _merge(self, pull: Pull, commit: str) -> Answer:
        """Merge like GitHub does, which closes the issue it names."""
        if commit != pull.commit:
            return Answer(409, {"message": "Head branch was modified."})
        merged = {"state": "closed", "merged_at": CHECKED, "merge_commit_sha": MAIN}
        pull.changes |= merged
        for named in CLOSES.finditer(pull.body):
            closed = {"state": "closed", "state_reason": "completed"}
            self.issues[int(named["number"]) - 1] |= closed
        return Answer(body={"merged": True, "sha": MAIN})

    def _list(self, inner: str, query: str) -> Answer | None:
        """Answer about commits, checks, reviews and who may do what."""
        is_first = "&page=1" in f"&{query}"
        if inner == "/pulls":
            pulls = [each.sent() for each in self.pulls] if is_first else []
            return Answer(body=[each for each in pulls if each["state"] == "open"])
        if found := re.fullmatch(r"/commits/(\w+)/(check-runs|statuses)", inner):
            return self._checks(found[1], found[2], is_first)
        if found := re.fullmatch(r"/issues/(\d+)/comments", inner):
            return Answer(body=self._talk(int(found[1])) if is_first else [])
        if found := re.fullmatch(r"/git/matching-refs/(.+)", inner):
            return Answer(body=self._branches(found[1]))
        if inner.startswith("/actions/workflows/") and not self.has_reviewer:
            return Answer(404, {"message": "Not Found"})
        if inner.startswith("/actions/"):
            runs = self._runs(inner, query)
            listed = {"total_count": len(runs), "workflow_runs": runs}
            return Answer(body=listed if is_first else listed | {"workflow_runs": []})
        if inner.startswith("/collaborators/"):
            is_owner = inner == "/collaborators/o/permission"
            return Answer(body={"permission": "admin" if is_owner else "read"})
        held = base64.b64encode(ON_PULLS.encode()).decode()
        fixed: dict[str, Any] = {
            "/commits": [{"sha": MAIN}],
            "/commits/HEAD": {"sha": MAIN, "html_url": "https://github.com/o/r/c"},
            "/contents/.github/workflows": [{"path": WORKFLOW}] * self.has_checks,
            f"/contents/{WORKFLOW}": {"content": held},
        }
        return Answer(body=fixed[inner]) if inner in fixed else None

    def _branches(self, start: str) -> list[dict[str, str]]:
        """List each branch whose name starts like this."""
        if not self.origin:
            return []
        names = self.origin.git("for-each-ref", "--format=%(refname)").splitlines()
        return [{"ref": name} for name in names if name.startswith(f"refs/{start}")]

    def _checks(self, commit: str, kind: str, first: bool) -> Answer:
        """List the checks on the main branch, or on a pull request's commit."""
        pull = self._at(commit)
        if kind == "statuses":
            return Answer(body=_status(pull) if pull and first else [])
        held = pull.checks if pull else self.main_checks
        page = held if first else []
        return Answer(body={"total_count": len(held), "check_runs": page})

    def _runs(self, inner: str, query: str) -> list[dict[str, Any]]:
        """List the runs of the checks on a commit, or those of the review."""
        if inner == "/actions/workflows/claude-review.yml/runs":
            return [_review_of(pull) for pull in self.pulls if pull.review]
        pull = self._at(re.sub(r".*head_sha=(\w+).*", r"\1", query))
        if not pull or not pull.checks:
            return []
        worst = {each["conclusion"] for each in pull.checks} - {"success"}
        ended = pull.is_checked and (worst.pop() if worst else "success")
        checked = {
            "id": pull.number,
            "path": WORKFLOW,
            "status": "completed" if ended else "in_progress",
            "conclusion": ended or None,
            "head_sha": pull.commit,
            "created_at": CHECKED,
        }
        return [checked]

    def _talk(self, number: int) -> list[dict[str, Any]]:
        """List what was said under a pull request, which is the verdict."""
        pull = next((each for each in self.pulls if each.number == number), None)
        if not pull or pull.review in (None, "running", "broken"):
            return []
        url = f"https://github.com/o/r/pull/{number}#issuecomment-{number}"
        said = verdict(str(pull.review), pull.commit, 700 + number, id=number)
        return [said | {"html_url": url}]


def _review_of(pull: Pull) -> dict[str, Any]:
    """Return the run that reviewed a pull request's commit."""
    is_running = pull.review == "running"
    failed = pull.review in ("CHANGES_REQUESTED", "broken")
    return run(
        id=700 + pull.number,
        display_title=f"Review of {pull.commit}",
        status="in_progress" if is_running else "completed",
        conclusion=None if is_running else "failure" if failed else "success",
    )


def _status(pull: Pull) -> list[dict[str, Any]]:
    """Return the check that the review puts on a commit."""
    if not pull.review:
        return []
    states = {"running": "pending", "LGTM": "success", "COMMENTS": "success"}
    return [
        {
            "id": 1,
            "context": "Claude review",
            "state": states.get(pull.review, "failure"),
            "target_url": "https://github.com/o/r/actions/runs/1",
            "creator": {"login": "github-actions[bot]"},
        }
    ]
