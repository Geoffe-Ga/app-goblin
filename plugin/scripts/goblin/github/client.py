"""The one way App Goblin sends a request to GitHub."""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from email.message import Message
from functools import cache
from http import HTTPStatus
from http.client import HTTPException
from typing import Any
from urllib.parse import urlsplit

API = "https://api.github.com"
API_VERSION = "2022-11-28"
TIMEOUT_SECONDS = 30
RATE_LIMITS = (HTTPStatus.FORBIDDEN, HTTPStatus.TOO_MANY_REQUESTS)
BROKEN_CONNECTION = (OSError, HTTPException)


class HelperError(Exception):
    """A job wasn't done, for a reason the person or a script should see."""

    exit_code = 1


class GitHubError(HelperError):
    """GitHub refused a request, or gave an answer that can't be used."""

    def __init__(
        self, status: int | None, reason: str, *, rate_limited: bool = False
    ) -> None:
        """Keep the status, which is None when no answer came at all.

        GitHub answers 403 to a key without access, and also to one that asked
        too much, so the status alone doesn't tell the two apart.
        """
        self.status = status
        self.reason = reason
        self.rate_limited = rate_limited
        answered = f"answered {status}" if status else "gave no answer"
        super().__init__(f"GitHub {answered}: {reason}")


class _KeepKeyAtHome(urllib.request.HTTPRedirectHandler):
    """Follow a redirect, but never show the key to another server."""

    def redirect_request(
        self, req: urllib.request.Request, *details: Any, **named: Any
    ) -> urllib.request.Request | None:
        """Drop the key when the new address is on another server."""
        following = super().redirect_request(req, *details, **named)
        if following and _server(following) != _server(req):
            following.remove_header("Authorization")
        return following


@cache
def _opener() -> urllib.request.OpenerDirector:
    """Return the one way out. Building it reads every certificate on the machine."""
    return urllib.request.build_opener(_KeepKeyAtHome)


def _server(request: urllib.request.Request) -> tuple[str, str]:
    """Return the part of an address that decides who receives a request."""
    address = urlsplit(request.full_url)
    return address.scheme, address.netloc


def _reason(refusal: urllib.error.HTTPError) -> str:
    """Find GitHub's own explanation in a refusal."""
    try:
        said = json.loads(refusal.read())
        message, details = said["message"], said.get("errors") or []
    except (ValueError, KeyError, TypeError, *BROKEN_CONNECTION):
        return "no reason given"
    if not isinstance(message, str):
        return "no reason given"
    listed = details if isinstance(details, list) else [details]
    explained = "; ".join(filter(None, map(_detail, listed)))
    return f"{message} ({explained})" if explained else message


def _refused(refusal: urllib.error.HTTPError) -> GitHubError:
    """Turn a refusal into an error that knows whether waiting would help."""
    reason = _reason(refusal)
    none_left = refusal.headers.get("X-RateLimit-Remaining") == "0"
    rate_limited = refusal.code in RATE_LIMITS and (
        none_left or "rate limit" in reason.lower()
    )
    return GitHubError(refusal.code, reason, rate_limited=rate_limited)


def _detail(problem: Any) -> str:
    """Put one part of a refusal into words. GitHub writes them three ways."""
    if not isinstance(problem, dict):
        return str(problem)
    if "message" in problem:
        return str(problem["message"])
    return ": ".join(
        str(problem[part]) for part in ("field", "code") if part in problem
    )


@dataclass(frozen=True)
class Reply:
    """A successful answer, before anything is read into it."""

    status: int
    headers: Message
    raw: bytes

    def json(self) -> Any:
        """Return the JSON in the answer, or None when there's no content.

        Raises:
            GitHubError: The content isn't JSON.
        """
        if not self.raw:
            return None
        try:
            return json.loads(self.raw)
        except ValueError as error:
            raise GitHubError(self.status, "not valid JSON") from error


def pick(found: Any, *names: str) -> dict[str, Any]:
    """Return the named parts of something GitHub sent.

    Raises:
        GitHubError: One of them isn't there.
    """
    parts = found if isinstance(found, dict) else {}
    try:
        return {name: parts[name] for name in names}
    except KeyError as error:
        raise GitHubError(HTTPStatus.OK, f"no {error.args[0]} in it") from error


@dataclass(frozen=True)
class Client:
    """Sends requests to GitHub with one key, which never shows when printed."""

    key: str = field(repr=False)
    api: str = API

    def request(self, method: str, path: str, body: object = None) -> Any:
        """Send one request and return the JSON in the answer.

        Raises:
            GitHubError: GitHub refused, didn't answer or didn't send JSON.
        """
        return self.send(method, path, body).json()

    def send(self, method: str, path: str, body: object = None) -> Reply:
        """Send one request and return the whole answer.

        Raises:
            GitHubError: GitHub refused or didn't answer.
        """
        request = urllib.request.Request(
            self.api + path,
            method=method,
            headers={
                "Authorization": f"Bearer {self.key}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "app-goblin",
                "X-GitHub-Api-Version": API_VERSION,
            },
        )
        if body is not None:
            request.data = json.dumps(body).encode()
            request.add_header("Content-Type", "application/json")
        try:
            with _opener().open(request, timeout=TIMEOUT_SECONDS) as answer:
                return Reply(answer.status, answer.headers, answer.read())
        except urllib.error.HTTPError as error:
            with error:
                raise _refused(error) from error
        except BROKEN_CONNECTION as error:
            cause = getattr(error, "reason", error)
            raise GitHubError(None, str(cause)) from error
