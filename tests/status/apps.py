"""Made-up apps, side by side on the pretend GitHub."""

import base64
import json
from dataclasses import dataclass, field
from typing import Any

from tests.github.fake import Answer, FakeGitHub
from tests.state import apps

HOME = "/repos/o/app-goblin-apps"
FILE = f"{HOME}/contents/apps.json"
DESIGNED = apps.SCOPED | {"DESIGN.md": "x"}
LAUNCHED = DESIGNED | {"LAUNCH.md": "x"}
OPEN = {"state": "open", "labels": []}
DONE = {"state": "closed", "state_reason": "completed", "labels": []}


@dataclass(frozen=True)
class App:
    """What GitHub holds of one app."""

    files: dict[str, str] = field(default_factory=dict)
    issues: tuple[dict[str, Any], ...] = ()
    pulls: tuple[dict[str, Any], ...] = ()
    checks: tuple[str, ...] = ("success",)


def put_app(fake: FakeGitHub, repo: str, app: App) -> None:
    """Pretend that a repo holds this app."""
    made = FakeGitHub()
    apps.put_on_github(made, app.files)
    apps.put_issues_on_github(made, list(app.issues))
    apps.put_pulls_on_github(made, [{"labels": []} | pull for pull in app.pulls])
    apps.put_checks_on_github(made, *app.checks)
    newest = f"/repos/{repo}/commits/HEAD/"
    for (method, path), answer in made.answers.items():
        address = path.replace("/repos/o/r", f"/repos/{repo}")
        address = address.replace(f"/repos/{repo}/commits/{apps.COMMIT}/", newest)
        fake.on(method, address, answer)


def put_repo(fake: FakeGitHub, repo: str, *, private: bool = True) -> None:
    """Pretend that a repo is there. GitHub finds it by a name in small letters too."""
    address = f"/repos/{repo.lower()}"
    facts = {"full_name": repo, "default_branch": "main", "private": private}
    fake.on("GET", address, Answer(body=facts))
    fake.on("GET", f"{address}/commits?per_page=1", Answer(body=[{"sha": "ab"}]))


def put_list(fake: FakeGitHub, text: str) -> None:
    """Pretend that the list of apps holds this text."""
    # GitHub breaks long text into lines, as this does.
    content = base64.encodebytes(text.encode()).decode()
    fake.on("GET", f"{FILE}?ref=HEAD", Answer(body={"content": content, "sha": "old"}))


def sign_in(fake: FakeGitHub, *listed: str) -> None:
    """Pretend that the person has a private list with these apps on it."""
    fake.on("GET", "/user", Answer(body={"login": "o"}))
    put_repo(fake, "o/app-goblin-apps")
    put_list(fake, json.dumps({"apps": [{"repo": repo} for repo in listed]}))
