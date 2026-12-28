"""Ask the Workshop's account service whose token this is, and what it may do."""

import hashlib
import http.client
import json
import re
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit

PRODUCT = "drain"
# See the board.
READ = f"{PRODUCT}:read"
# Send counts and questions for repos that are already on the list.
WRITE = f"{PRODUCT}:write"
# Change which repos are on the list. Only the page's own sign-in gets this one, so
# an assistant can never add a repo.
REPOS = f"{PRODUCT}:repos"
SCOPES = (READ, WRITE, REPOS)
# What an assistant may ask for when it signs in.
OFFERED = (READ, WRITE)

BEARER = re.compile(r"Bearer oat_[^\s]{1,4000}", re.IGNORECASE)
# The token and the service key travel on this connection, so plain HTTP is only for a
# service on Railway's private network.
ORIGIN = re.compile(
    r"https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?"
    r"|http://[a-zA-Z0-9-]+\.railway\.internal(:[0-9]{1,5})?"
)
MIN_KEY = 32
MAX_ANSWER = 16 * 1024
SECONDS = 8


class RefusedError(Exception):
    """A request that gets no answer beyond its status."""

    def __init__(self, status: int) -> None:
        """Keep the HTTP status to answer with."""
        super().__init__(str(status))
        self.status = status


@dataclass(frozen=True)
class Grant:
    """Who asks, as a name that says nothing about them, and what they may do."""

    account: str
    scopes: frozenset[str]
    time_zone: str = "UTC"


class Authorizer(Protocol):
    """Anything that turns an Authorization header into a grant."""

    def __call__(self, bearer: str) -> Grant:
        """Return the grant, or raise RefusedError."""


def read_grant(body: bytes) -> Grant:
    """Read the account service's answer. Raises ValueError if it isn't one."""
    answer = json.loads(body)
    known = answer if isinstance(answer, dict) else {}
    subject, scopes = known.get("account_id"), known.get("scopes")
    if not isinstance(subject, str) or not subject or not isinstance(scopes, list):
        raise ValueError
    zone = known.get("time_zone")
    return Grant(
        account=hashlib.sha256(subject.encode()).hexdigest(),
        scopes=frozenset(SCOPES).intersection(s for s in scopes if isinstance(s, str)),
        time_zone=zone if isinstance(zone, str) and zone else "UTC",
    )


class AccountService:
    """The Workshop's account service. It checks every token, on every call."""

    def __init__(self, origin: str, key: str) -> None:
        """Refuse to start without a safe address and a real key."""
        if len(key) < MIN_KEY or not ORIGIN.fullmatch(origin):
            problem = "The account service's address or key is missing."
            raise ValueError(problem)
        self._address = urlsplit(origin)
        self._port = self._address.port
        self._key = key

    def __call__(self, bearer: str) -> Grant:
        """Return the grant behind a token, or raise RefusedError."""
        if not BEARER.fullmatch(bearer):
            raise RefusedError(401)
        try:
            status, body = self._ask(bearer)
            grant = read_grant(body) if status == 200 else None
        except (OSError, http.client.HTTPException, ValueError):
            raise RefusedError(503) from None
        if grant is None:
            raise RefusedError(status if status in (401, 403) else 503)
        return grant

    def _ask(self, bearer: str) -> tuple[int, bytes]:
        """Send the token over, and bring back the status and the answer."""
        secure = self._address.scheme == "https"
        connect = http.client.HTTPSConnection if secure else http.client.HTTPConnection
        client = connect(self._address.hostname or "", self._port, timeout=SECONDS)
        try:
            client.request(
                "POST",
                f"/api/internal/pilot/{PRODUCT}/authorize",
                body=b"",
                headers={
                    "Authorization": bearer,
                    "X-Creekmasons-Service-Key": self._key,
                },
            )
            response = client.getresponse()
            return response.status, response.read(MAX_ANSWER)
        finally:
            client.close()
