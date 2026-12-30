"""The board's tools: who may call each one, and what it answers."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from drain_board import views
from drain_board.counts import VERSION
from drain_board.grants import READ, REPOS, WRITE, Grant
from drain_board.reports import (
    HOUR,
    MAX_QUESTIONS,
    MAX_REPOS,
    BadReportError,
    fields,
    read_count,
    read_repo,
    read_report,
    write_hour,
)
from drain_board.store import ListFullError, NotOnTheListError, Store

OLD_SCRIPT = (
    "Saved. The script that counted these is older than the board's, "
    "drain_board/counts.py in Geoffe-Ga/app-goblin. The counts still go in. If you "
    "write to the person anyway, say in a line that the check needs the newer copy."
)
PAGE_URI = "ui://drain-goblin/dashboard.html"
Answer = tuple[str, dict[str, Any]]

NOTHING: dict[str, Any] = {
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}
ONE_REPO: dict[str, Any] = {
    "type": "object",
    "properties": {"repo": {"type": "string", "description": "owner/name"}},
    "required": ["repo"],
    "additionalProperties": False,
}
QUESTION: dict[str, Any] = {
    "type": "object",
    "properties": {
        "text": {
            "type": "string",
            "description": "The question in your own words, in one sentence. Leave out "
            "secrets, and names of repos that aren't on the list.",
        },
        "app": {
            "type": "string",
            "description": "aibo://session/... or aibo://task/...",
        },
        "web": {
            "type": "string",
            "description": "The same place on https://claude.ai/",
        },
    },
    "required": ["text", "app", "web"],
    "additionalProperties": False,
}
REPORT: dict[str, Any] = {
    "type": "object",
    "properties": {
        "repos": {
            "type": "array",
            "maxItems": MAX_REPOS,
            "items": {
                "type": "object",
                "properties": {
                    "repo": {"type": "string"},
                    "open": {"type": "integer", "minimum": 0},
                    "from": {"type": "string", "description": "2026-01-02T15:00:00Z"},
                    "hours": {
                        "type": "array",
                        "description": "[hours after `from`, filed, closed]",
                        "items": {"type": "array", "items": {"type": "integer"}},
                    },
                    "questions": {
                        "type": "array",
                        "maxItems": MAX_QUESTIONS,
                        "description": "All that wait on the person in this repo now. "
                        "An empty list clears them. Leave it out to keep them.",
                        "items": QUESTION,
                    },
                },
                "required": ["repo", "open", "from", "hours"],
                "additionalProperties": False,
            },
        },
        "script": {
            "type": "integer",
            "minimum": 1,
            "description": "The version that counts.py wrote in its report.",
        },
    },
    "required": ["repos"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Call:
    """One call: whose it is, what they sent, and when."""

    store: Store
    grant: Grant
    sent: Mapping[str, Any]
    now: datetime

    @property
    def hour(self) -> int:
        """The current hour, in hours since 1970."""
        return int(self.now.timestamp()) // HOUR


@dataclass(frozen=True)
class Tool:
    """A tool as the chat sees it, with the one permission it needs."""

    name: str
    title: str
    description: str
    scope: str
    run: Callable[[Call], Answer]
    schema: dict[str, Any]
    page_only: bool = False
    draws: bool = False
    deletes: bool = False

    def listing(self) -> dict[str, Any]:
        """Describe the tool the way MCP lists it."""
        reads = self.scope == READ
        shown: dict[str, Any] = {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": self.schema,
            "annotations": {
                "readOnlyHint": reads,
                "destructiveHint": self.deletes,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        }
        ui: dict[str, Any] = {}
        if self.draws:
            ui["resourceUri"] = PAGE_URI
        if self.page_only:
            ui["visibility"] = ["app"]
        if ui:
            shown["_meta"] = {"ui": ui}
        return shown


def show_card(call: Call) -> Answer:
    """Draw the three busiest repos."""
    fields(call.sent, set(), set())
    zone = views.zone_of(call.grant.time_zone)
    view = views.card(call.store.read(call.grant.account), call.now, zone)
    return views.summary(view), view


def show_page(call: Call) -> Answer:
    """Give the page everything."""
    fields(call.sent, set(), set())
    return "The board for its page.", views.page(call.store.read(call.grant.account))


def list_repos(call: Call) -> Answer:
    """Say which repos to count, and from which hour."""
    fields(call.sent, set(), set())
    due = call.store.due(call.grant.account, call.hour)
    listed = [{"repo": repo, "from": write_hour(hour)} for repo, hour in due]
    words = "Count these repos and no others." if listed else "No repos. Send nothing."
    return words, {"repos": listed}


def report(call: Call) -> Answer:
    """Keep a report, and say so if an old copy of the script made it."""
    sent = fields(call.sent, {"repos"}, {"script"})
    # The first copies sent no version.
    is_old = read_count(sent.get("script", 1)) < VERSION
    reports = read_report(sent["repos"], call.hour)
    try:
        call.store.save(call.grant.account, reports, int(call.now.timestamp()))
    except NotOnTheListError:
        # Without the name: it may be private, and this answer lands in a chat.
        problem = (
            "A repo in this report isn't on the person's list, so none of it was "
            "kept. Ask for the list again, and send only what's on it."
        )
        raise BadReportError(problem) from None
    words = OLD_SCRIPT if is_old else "Saved."
    return words, {"saved": len(reports), "script_is_old": is_old}


def add_repo(call: Call) -> Answer:
    """Put a repo on the list."""
    repo = read_repo(fields(call.sent, {"repo"}, set())["repo"])
    try:
        added = call.store.add(call.grant.account, repo)
    except ListFullError:
        problem = f"The list holds {MAX_REPOS} repos at most."
        raise BadReportError(problem) from None
    return "Added." if added else "Already there.", {"added": added}


def remove_repo(call: Call) -> Answer:
    """Take a repo off the list and delete what's held for it."""
    repo = read_repo(fields(call.sent, {"repo"}, set())["repo"])
    removed = call.store.remove(call.grant.account, repo)
    return "Removed." if removed else "It wasn't there.", {"removed": removed}


TOOLS = (
    Tool(
        "drain_show_dashboard",
        "Show the drains",
        "Shows how the person's drains are going: a week of open issues, in 4-hour "
        "steps, for the three repos on their list where most is happening. Useful when "
        "they ask how their drains, repos or coding agents are doing, or to see App "
        "Goblin's dashboard. If the chat can't draw the card, give its one-line "
        "summary and its link. When the card shows, don't repeat it in words.",
        READ,
        show_card,
        NOTHING,
        draws=True,
    ),
    Tool(
        "drain_show_history",
        "The whole board",
        "Everything on the board, for its own page.",
        READ,
        show_page,
        NOTHING,
        page_only=True,
    ),
    Tool(
        "drain_list_repos",
        "Repos to count",
        "Lists the repos that the person added, with the hour to count from. Useful "
        "right before a check. Only these may be counted, reported or named. Only the "
        "person can change the list, on their page.",
        READ,
        list_repos,
        NOTHING,
    ),
    Tool(
        "drain_report",
        "Send the counts",
        "Saves how many issues are open in each listed repo, how many were filed and "
        "closed in each hour, and what waits on the person. A report that names any "
        "other repo is refused whole. Sending the same hours again replaces them.",
        WRITE,
        report,
        REPORT,
    ),
    Tool(
        "drain_add_repo",
        "Add a repo",
        "Adds a repo to the person's list, from their page.",
        REPOS,
        add_repo,
        ONE_REPO,
        page_only=True,
    ),
    Tool(
        "drain_remove_repo",
        "Remove a repo",
        "Takes a repo off the person's list, from their page, and deletes its counts "
        "and questions.",
        REPOS,
        remove_repo,
        ONE_REPO,
        page_only=True,
        deletes=True,
    ),
)
BY_NAME = {tool.name: tool for tool in TOOLS}


def utc_now() -> datetime:
    """Tell the time."""
    return datetime.now(UTC)
