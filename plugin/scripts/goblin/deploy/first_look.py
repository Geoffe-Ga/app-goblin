"""Prove that the first live version is a test version before anyone gets the link."""

from collections.abc import Iterator

from goblin.deploy.site import Ask

HEALTH = "/health"
MARK = "Test version."
# One of the addresses that stage.py in the app keeps closed.
SIGN_UP = "/sign-up"
REFUSED = 403


def find_problems(ask: Ask) -> Iterator[str]:
    """Name what has to change before the person gets the link."""
    health = ask("GET", HEALTH)
    if not health.went_well:
        yield f"{HEALTH} {health}. Read the deploy's log on Railway."
        return
    front = ask("GET", "/")
    if not front.went_well:
        yield f"The front page {front}, so people would see an error."
    elif MARK not in front.text:
        yield "The front page doesn't say that it's a test version."
    sign_up = ask("POST", SIGN_UP)
    if sign_up.status != REFUSED:
        yield f"Sign-ups aren't closed: {SIGN_UP} {sign_up} and not {REFUSED}."
