"""What the files in an app and the scripts here have to agree on."""

from collections.abc import Iterator
from pathlib import Path

HEALTH = "/health"
# How each page of a test version starts what it says.
MARK = "Test version."
# One of the addresses that stage.py in the app keeps closed until the launch.
SIGN_UP = "/sign-up"
# What online.py in the app adds to each answer.
VERSION = "x-app-version"


def find_in_package(app: Path, name: str) -> Iterator[Path]:
    """Find a file beside the server's code, in an app with either layout."""
    for place in (f"*/{name}", f"*/*/{name}"):
        yield from app.glob(place)
