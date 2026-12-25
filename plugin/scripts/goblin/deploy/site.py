"""Ask a live app for one of its pages, the way a stranger's browser would."""

import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPException

from goblin.deploy.shared import VERSION

# An app that sleeps when nobody uses it takes a while to wake up.
TIMEOUT_SECONDS = 20
# Enough for any front page. A bigger answer is cut, so it can't fill the memory.
LONGEST = 2_000_000
ADDRESS = re.compile(
    r"https://(?!\d+(?:\.\d+)*/?$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}/?"
)


class BadAddressError(ValueError):
    """This isn't the address of a live app."""

    def __init__(self) -> None:
        """Say what an address looks like."""
        super().__init__(
            "Write the address like https://salon.up.railway.app, and nothing more."
        )


@dataclass(frozen=True)
class Answer:
    """What came back. The status is None when nothing did."""

    status: int | None
    text: str = ""
    # The commit that the app was built from, when it says so.
    version: str = ""
    leads_to: str = ""

    @property
    def went_well(self) -> bool:
        """Say whether the app did what it was asked."""
        return self.status is not None and 200 <= self.status < 300

    @property
    def is_up(self) -> bool:
        """Say whether a visitor gets a page, or is sent on to one like a sign-in."""
        return self.status is not None and 200 <= self.status < 400

    def __str__(self) -> str:
        """Say what came back, to finish a sentence."""
        return f"answered {self.status}" if self.status else "gave no answer"


# A method and a path, like GET and /health.
Ask = Callable[[str, str], Answer]


class _StayHere(urllib.request.HTTPRedirectHandler):
    """Take a redirect as the answer, because it could lead to another site."""

    def redirect_request(self, *_: object) -> None:
        """Follow nothing."""


def clean_address(text: str) -> str:
    """Return the address of a live app without a slash at the end.

    Raises:
        BadAddressError: It has a path, a port or a login in it, or isn't https.
    """
    address = text.strip().lower()
    if not ADDRESS.fullmatch(address):
        raise BadAddressError
    return address.rstrip("/")


def open_site(address: str, timeout: int = TIMEOUT_SECONDS) -> Ask:
    """Return a way to ask one live app for its pages."""
    opener = urllib.request.build_opener(_StayHere)

    def ask(method: str, path: str) -> Answer:
        request = urllib.request.Request(
            f"{address}{path}",
            data=b"" if method == "POST" else None,
            headers={"User-Agent": "app-goblin"},
            method=method,
        )
        try:
            with opener.open(request, timeout=timeout) as reply:
                text = reply.read(LONGEST).decode("utf-8", errors="replace")
                return Answer(reply.status, text, reply.headers.get(VERSION, ""))
        except urllib.error.HTTPError as refusal:
            with refusal:
                return Answer(
                    refusal.code,
                    version=refusal.headers.get(VERSION, ""),
                    leads_to=refusal.headers.get("Location", ""),
                )
        except (OSError, HTTPException):
            return Answer(None)

    return ask
