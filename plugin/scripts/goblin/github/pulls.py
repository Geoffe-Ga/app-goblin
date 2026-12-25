"""Open and update pull requests, and read what people say about them."""

import argparse
from http import HTTPStatus
from typing import Any

from goblin.github.client import Client, GitHubError, HelperError, pick
from goblin.github.commands import add_body, add_command, number
from goblin.github.issues import is_trusted
from goblin.github.pages import IncompleteListError, read_all

NO_BRANCH = "name the branch"
# GitHub's own addresses can't change a draft. These are Duet's.
DRAFT_ROUTES = {True: "convert_to_draft", False: "ready_for_review"}
DRAFT_BUTTONS = {True: "Convert to draft", False: "Ready for review"}


class OnlyInDuetError(HelperError):
    """Duet answers this address, and GitHub doesn't."""

    def __init__(self, button: str) -> None:
        """Say what the person can press instead."""
        super().__init__(
            "This only works inside Duet. "
            f'On GitHub, open the pull request and press "{button}".'
        )


def describe(found: Any) -> dict[str, Any]:
    """Pick the useful parts of a pull request."""
    parts = pick(
        found,
        *("number", "title", "state", "draft", "user"),
        *("head", "base", "merged_at", "html_url"),
    )
    return {
        "number": parts["number"],
        "title": parts["title"],
        "state": "merged" if parts["merged_at"] else parts["state"],
        "draft": parts["draft"],
        "author": _login(found),
        "branch": parts["head"]["ref"],
        "from": (parts["head"]["repo"] or {}).get("full_name"),
        "commit": parts["head"]["sha"],
        "base": parts["base"]["ref"],
        "url": parts["html_url"],
    }


def read_pull(client: Client, repo: str, wanted: int) -> dict[str, Any]:
    """Return one pull request, with its text, labels and whether it can merge.

    "mergeable" is None while GitHub is still working that out.
    """
    found = client.request("GET", f"/repos/{repo}/pulls/{wanted}")
    more = pick(found, "body", "labels", "mergeable", "changed_files")
    return describe(found) | {
        "body": more["body"] or "",
        "labels": [label["name"] for label in more["labels"]],
        "mergeable": more["mergeable"],
        "files": more["changed_files"],
    }


def find_open(client: Client, repo: str, branch: str) -> dict[str, Any] | None:
    """Return the open pull request for a branch of this repo, or None."""
    owner = repo.partition("/")[0]
    path = f"/repos/{repo}/pulls"
    found = read_all(client, path, state="open", head=f"{owner}:{branch}")
    for pull in map(describe, found):
        # GitHub drops a filter it can't read, and a fork can use the same name.
        same_repo = (pull["from"] or "").lower() == repo.lower()
        if same_repo and pull["branch"] == branch:
            return pull
    return None


def open_pull(client: Client, repo: str, content: dict[str, Any]) -> dict[str, Any]:
    """Open a pull request, or return the one its branch already has.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        content: The title, body, head, base and draft, as GitHub names them.
            No base means the repo's default branch.
    """
    if existing := find_open(client, repo, content["head"]):
        return existing | {"created": False}
    if not content["base"]:
        found = client.request("GET", f"/repos/{repo}")
        content = content | {"base": pick(found, "default_branch")["default_branch"]}
    created = client.request("POST", f"/repos/{repo}/pulls", content)
    return describe(created) | {"created": True}


def set_draft(client: Client, repo: str, wanted: int, *, draft: bool) -> dict[str, Any]:
    """Turn a pull request into a draft, or back.

    Raises:
        OnlyInDuetError: This isn't Duet, so a person has to press the button.
    """
    path = f"/repos/{repo}/pulls/{wanted}"
    pull = describe(client.request("GET", path))
    if pull["draft"] is draft:
        return pull
    try:
        client.send("POST", f"{path}/ccr/{DRAFT_ROUTES[draft]}")
    except GitHubError as error:
        if error.status == HTTPStatus.NOT_FOUND:
            raise OnlyInDuetError(DRAFT_BUTTONS[draft]) from error
        raise
    return pull | {"draft": draft}


def list_files(client: Client, repo: str, wanted: int) -> list[Any]:
    """Return each file a pull request changes, as GitHub sent it.

    Raises:
        IncompleteListError: GitHub left some out, as it does past 3,000.
    """
    path = f"/repos/{repo}/pulls/{wanted}"
    total = read_pull(client, repo, wanted)["files"]
    files = read_all(client, f"{path}/files")
    if len(files) != total:
        problem = f"GitHub counts {total} files and sent {len(files)}"
        raise IncompleteListError(f"{path}/files", problem)
    return files


def list_comments(client: Client, repo: str, wanted: int) -> list[dict[str, Any]]:
    """Return the conversation and the reviews' own words, oldest first."""
    talk = read_all(client, f"/repos/{repo}/issues/{wanted}/comments")
    reviews = read_all(client, f"/repos/{repo}/pulls/{wanted}/reviews")
    said = [_describe_comment(comment) | {"kind": "comment"} for comment in talk]
    for review in reviews:
        kind = review["state"].lower()
        # A review nobody sent yet, or one that only holds comments on lines.
        if kind == "pending" or (kind == "commented" and not review["body"]):
            continue
        dated = review | {"created_at": review["submitted_at"]}
        said.append(_describe_comment(dated) | {"kind": kind})
    return sorted(said, key=lambda comment: str(comment["at"]))


def list_threads(client: Client, repo: str, wanted: int) -> list[dict[str, Any]]:
    """Return each thread on a line of code, and whether it has an answer."""
    path = f"/repos/{repo}/pulls/{wanted}"
    author = _login(client.request("GET", path))
    threads: dict[int, list[Any]] = {}
    for comment in sorted(read_all(client, f"{path}/comments"), key=_number):
        start = comment.get("in_reply_to_id") or comment["id"]
        threads.setdefault(start, []).append(comment)
    return [_describe_thread(thread, author) for thread in threads.values()]


def answer_thread(
    client: Client, repo: str, wanted: int, thread: int, body: str
) -> dict[str, Any]:
    """Reply to a comment on a line of code, in its own thread."""
    path = f"/repos/{repo}/pulls/{wanted}/comments/{thread}/replies"
    made = pick(client.request("POST", path, {"body": body}), "id", "html_url")
    return {"id": made["id"], "url": made["html_url"]}


def _number(comment: Any) -> int:
    """Return a comment's id. A later comment has a higher one."""
    return int(comment["id"])


def _login(written: Any) -> str | None:
    """Return who wrote something, or None when the account is gone."""
    login = (written["user"] or {}).get("login")
    return str(login) if login else None


def _describe_comment(comment: Any) -> dict[str, Any]:
    """Pick the useful parts of anything a person or a bot wrote."""
    parts = pick(comment, "id", "user", "created_at", "body", "html_url")
    # GitHub doesn't say who edited a comment, and sends no time for a review.
    changed = comment.get("updated_at")
    return {
        "id": parts["id"],
        "author": _login(comment),
        "trusted": is_trusted(comment),
        "at": parts["created_at"],
        "edited": changed != parts["created_at"] if changed else None,
        "body": parts["body"] or "",
        "url": parts["html_url"],
    }


def _describe_thread(thread: list[Any], pull_author: str | None) -> dict[str, Any]:
    """Describe the comments on one line of code."""
    first = pick(thread[0], "id", "path", "line", "original_line")
    return {
        "id": first["id"],
        "file": first["path"],
        "line": first["line"] or first["original_line"],
        "outdated": first["line"] is None and first["original_line"] is not None,
        "answered": _is_answered(thread, pull_author),
        "comments": [_describe_comment(comment) for comment in thread],
    }


def _is_answered(thread: list[Any], pull_author: str | None) -> bool:
    """Say whether the last word in a thread is an answer.

    Whoever started the thread may be asking again, so their own last word
    isn't one. The exception is the pull request's author, because the goblin
    answers under the person's name. A stranger's words change nothing.
    """
    asker = _login(thread[0])
    replies = [
        reply for reply in thread[1:] if is_trusted(reply) or _login(reply) == asker
    ]
    if not replies or not is_trusted(replies[-1]):
        return False
    return _login(replies[-1]) != asker or (asker is not None and asker == pull_author)


def _run_open(client: Client, options: argparse.Namespace) -> Any:
    content = {
        "title": options.title,
        "body": options.body,
        "head": options.branch,
        "base": options.base,
        "draft": options.draft,
    }
    return open_pull(client, options.repo, content)


def _run_read(client: Client, options: argparse.Namespace) -> Any:
    return read_pull(client, options.repo, options.number)


def _run_edit(client: Client, options: argparse.Namespace) -> Any:
    named = {"title": options.title, "body": options.body}
    changes = {name: text for name, text in named.items() if text is not None}
    path = f"/repos/{options.repo}/pulls/{options.number}"
    return describe(client.request("PATCH", path, changes))


def _run_draft(client: Client, options: argparse.Namespace) -> Any:
    return set_draft(client, options.repo, options.number, draft=True)


def _run_ready(client: Client, options: argparse.Namespace) -> Any:
    return set_draft(client, options.repo, options.number, draft=False)


def _run_files(client: Client, options: argparse.Namespace) -> Any:
    return [
        {
            "file": file["filename"],
            "was": file.get("previous_filename"),
            "status": file["status"],
            "added": file["additions"],
            "removed": file["deletions"],
        }
        for file in list_files(client, options.repo, options.number)
    ]


def _run_comments(client: Client, options: argparse.Namespace) -> Any:
    return list_comments(client, options.repo, options.number)


def _run_threads(client: Client, options: argparse.Namespace) -> Any:
    threads = list_threads(client, options.repo, options.number)
    return [
        thread for thread in threads if not (options.unanswered and thread["answered"])
    ]


def _run_answer(client: Client, options: argparse.Namespace) -> Any:
    return answer_thread(
        client, options.repo, options.number, options.thread, options.body
    )


def _branch(text: str) -> str:
    """Refuse an empty name, which would match every branch."""
    if not text.strip():
        raise argparse.ArgumentTypeError(NO_BRANCH)
    return text


def add_pull_commands(parser: argparse.ArgumentParser) -> None:
    """Describe the commands that work on pull requests."""
    commands = parser.add_subparsers(required=True)

    opening = add_command(
        commands, "open", _run_open, "open a pull request, once for each branch"
    )
    opening.add_argument("branch", type=_branch, help="a branch that's been pushed")
    opening.add_argument("--title", required=True)
    add_body(opening, required=True)
    opening.add_argument("--base", help="where it goes (default: the main branch)")
    opening.add_argument("--draft", action="store_true")

    edit = add_command(commands, "edit", _run_edit, "change its title or text")
    edit.add_argument("number", type=number)
    edit.add_argument("--title")
    add_body(edit, required=False)

    threads = add_command(
        commands, "threads", _run_threads, "read the comments on lines of code"
    )
    threads.add_argument("number", type=number)
    threads.add_argument(
        "--unanswered", action="store_true", help="only those without an answer"
    )

    answer = add_command(
        commands, "answer", _run_answer, "answer a comment on a line of code"
    )
    answer.add_argument("number", type=number)
    answer.add_argument("thread", type=number, help="the id that threads gives")
    add_body(answer, required=True)

    for name, run, about in (
        ("read", _run_read, "read a pull request"),
        ("draft", _run_draft, "turn it into a draft"),
        ("ready", _run_ready, "turn a draft back"),
        ("files", _run_files, "list the files it changes"),
        ("comments", _run_comments, "read the conversation and the reviews"),
    ):
        add_command(commands, name, run, about).add_argument("number", type=number)
