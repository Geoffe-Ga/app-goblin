"""Say what this session can do, so a skill can say what won't work here.

Claude passes the names of its tools, because a script can't see them:

    python3 capabilities.py --tools "Artifact,mcp__chat__start_thread_session"

It prints one line for each ability: yes, no or unknown, then the reason.
Only a yes means that it works. Where this script can't run at all, the session
can't run code, and planning is what's left.
"""

import argparse
import os
import sys
from typing import NamedTuple

from goblin.github.client import API, Client, GitHubError

# The last part of a tool's name. What comes before it differs between apps.
PAGE_TOOLS = frozenset({"Artifact", "publish_files", "publish_version"})
THREAD_TOOLS = frozenset({"start_thread_session"})


class Ability(NamedTuple):
    """One thing a session may be able to do."""

    name: str
    answer: str
    reason: str

    def __str__(self) -> str:
        """Return the line a skill reads."""
        return f"{self.name}: {self.answer} ({self.reason})"


def check_github(key: str | None, api: str = API) -> Ability:
    """Ask GitHub a question that costs nothing and changes nothing."""
    if not key:
        return Ability("github", "no", "this session has no GitHub key")
    try:
        Client(key, api).request("GET", "/rate_limit")
    except GitHubError as error:
        return Ability("github", "no", " ".join(str(error).split()))
    return Ability("github", "yes", "it answered, but each repo needs its own check")


def check_tool(name: str, known: frozenset[str], tools: str | None) -> Ability:
    """Look for a tool that does the job among the ones Claude listed."""
    if tools is None:
        return Ability(name, "unknown", "run this again with --tools")
    held = {tool.rsplit("__", 1)[-1] for tool in tools.replace(",", " ").split()}
    found = sorted(held & known)
    if not found:
        return Ability(name, "no", "none of Claude's tools here does it")
    return Ability(name, "yes", f"with {found[0]}")


def main(argv: list[str] | None = None) -> int:
    """Print every ability."""
    parser = argparse.ArgumentParser(
        description="Say what this session can do. Only a yes means that it works."
    )
    parser.add_argument("--tools", help="the names of Claude's tools, with commas")
    tools = parser.parse_args(argv).tools
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    for ability in (
        Ability("code", "yes", "this script ran"),
        check_github(key),
        check_tool("page", PAGE_TOOLS, tools),
        check_tool("threads", THREAD_TOOLS, tools),
    ):
        print(ability)
    return 0


if __name__ == "__main__":
    sys.exit(main())
