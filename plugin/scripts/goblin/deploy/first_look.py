"""Prove that the first live version is a test version before anyone gets the link."""

from collections.abc import Iterator

from goblin.deploy.shared import HEALTH, MARK, SIGN_UP
from goblin.deploy.site import Ask

REFUSED = 403


def find_problems(ask: Ask) -> Iterator[str]:
    """Name what has to change before the person gets the link."""
    health = ask("GET", HEALTH)
    if not health.went_well:
        yield f"{HEALTH} {health}. Read the deploy's log on Railway."
        return
    front = ask("GET", "/")
    if front.is_up and not front.went_well:
        yield (
            f"The front page sends people on to {front.leads_to or 'another address'}, "
            "so the mark can't be checked. Let the front page answer by itself."
        )
    elif not front.went_well:
        yield f"The front page {front}, so people would see an error."
    elif MARK not in front.text:
        yield "The front page doesn't say that it's a test version."
    sign_up = ask("POST", SIGN_UP)
    if sign_up.status != REFUSED:
        yield f"Sign-ups aren't closed: {SIGN_UP} {sign_up} and not {REFUSED}."
