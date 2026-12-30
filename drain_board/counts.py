"""Count a repo's issues with GitHub's search, for the board.

    python3 counts.py list.json    write the report for drain_report to stdout

`list.json` holds what drain_list_repos answered. It stands alone, with only the
standard library and GitHub's `gh`, because Duet's hourly check runs it as it is. It
asks GitHub about the listed repos and nothing else, and prints no other name.

Pull requests don't count, and neither do issues with the label `epic`.
"""

import json
import subprocess  # nosec B404
import sys
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

# Goes up with every change here. The board compares it with its own copy's, and says so
# when the one that counted is older.
VERSION = 2
STAMP = "%Y-%m-%dT%H:%M:%SZ"
PER_PAGE = 100
# GitHub's search never gives more than this for one question.
MOST = 1000
# What GitHub says of a repo that's gone, or that this sign-in may not see.
UNSEEN = "cannot be searched"
# Seconds between searches. GitHub allows 30 a minute.
PAUSE = 2.1
TOO_LOW = (
    "Warning: the count for {} is too low. {} issues were {} in the second from {}, "
    "and GitHub returns {} at most."
)
Search = Callable[[str, int], dict[str, Any]]


class SearchError(Exception):
    """GitHub didn't answer. `missing` is true if it can't see the repo."""

    def __init__(self, missing: bool) -> None:
        """Keep why, without the words that GitHub sent."""
        super().__init__("GitHub's search didn't answer.")
        self.missing = missing


def search_github(question: str, page: int) -> dict[str, Any]:
    """Ask GitHub's search one question."""
    time.sleep(PAUSE)
    command = ["gh", "api", "-X", "GET", "search/issues", "-f", f"q={question}"]
    command += ["-F", f"per_page={PER_PAGE}", "-F", f"page={page}"]
    done = subprocess.run(  # nosec B603
        command, capture_output=True, text=True, check=False, timeout=60
    )
    if done.returncode:
        # A question that GitHub can't read is a 422 too, so its words have to say it.
        raise SearchError(missing="HTTP 422" in done.stderr and UNSEEN in done.stdout)
    answer: dict[str, Any] = json.loads(done.stdout)
    if answer.get("incomplete_results"):
        raise SearchError(missing=False)
    return answer


def moment(text: str) -> datetime:
    """Read a moment the way GitHub writes it."""
    return datetime.strptime(text, STAMP).replace(tzinfo=UTC)


def times(
    search: Search, repo: str, field: str, start: datetime, end: datetime
) -> list[datetime]:
    """List when issues were `created` or `closed`, from `start` up to `end`."""
    last = end - timedelta(seconds=1)
    span = f"{field}:{start.strftime(STAMP)}..{last.strftime(STAMP)}"
    question = f"repo:{repo} is:issue -label:epic {span}"
    answer = search(question, 1)
    total = answer["total_count"]
    if total > MOST and end - start > timedelta(seconds=1):
        middle = start + timedelta(seconds=int((end - start).total_seconds()) // 2)
        earlier = times(search, repo, field, start, middle)
        return earlier + times(search, repo, field, middle, end)
    if total > MOST:
        # A second can't be split any further.
        when = start.strftime(STAMP)
        print(TOO_LOW.format(repo, total, field, when, MOST), file=sys.stderr)
    found = list(answer["items"])
    page = 1
    while len(found) < min(total, MOST) and answer["items"]:
        page += 1
        answer = search(question, page)
        found += answer["items"]
    return [moment(item[f"{field}_at"]) for item in found]


def count_repo(search: Search, repo: str, start: str, now: datetime) -> dict[str, Any]:
    """Count one repo from the hour `start` until now."""
    since = moment(start)
    is_open = search(f"repo:{repo} is:issue is:open -label:epic", 1)["total_count"]
    filed, closed = (
        Counter(
            int((when - since).total_seconds()) // 3600
            for when in times(search, repo, field, since, now)
        )
        for field in ("created", "closed")
    )
    hours = [[hour, filed[hour], closed[hour]] for hour in sorted(filed | closed)]
    return {"repo": repo, "open": is_open, "from": start, "hours": hours}


def count_all(
    search: Search, listed: list[dict[str, str]], now: datetime
) -> dict[str, Any]:
    """Count every listed repo. One that GitHub won't show is named apart."""
    repos = []
    unseen = []
    for entry in listed:
        try:
            repos.append(count_repo(search, entry["repo"], entry["from"], now))
        except SearchError as error:
            if not error.missing:
                raise
            unseen.append(entry["repo"])
    return {"report": {"repos": repos, "script": VERSION}, "unseen": unseen}


def main(argv: list[str]) -> int:
    """Read the list, count, and print the report."""
    if len(argv) != 1:
        print("Usage: counts.py list.json", file=sys.stderr)
        return 2
    with open(argv[0], encoding="utf-8") as file:
        listed = json.load(file)["repos"]
    try:
        counted = count_all(search_github, listed, datetime.now(UTC))
    except SearchError as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(counted, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
