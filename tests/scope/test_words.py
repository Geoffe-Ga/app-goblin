"""Each size says what someone could do, in words that need no computer science."""

import json
from pathlib import Path

import pytest
import spec
from goblin.scope.words import SOMEONE, TECHNOLOGY, names_only_technology

from tests.scope.conftest import data, page


@pytest.mark.parametrize(
    "line",
    [
        "Postgres.",
        "Set up a REST API with JWT auth.",
        "A webhook worker and 2 queues",
        "CI/CD pipeline",
        "A new Next.js frontend, and TypeScript models",
        "Redis and a job queue for emails",
        "next js on the front",
        "Start a Docker server and show the API",
        "Set up Redis and Docker for you",
        "Redis for users",
        "A Postgres database, for the members.",
        # Fair, and refused. The message asks for a line that says who does what.
        "A database of plants.",
    ],
)
def test_a_line_that_only_names_technology_is_caught(line: str) -> None:
    """Nobody can choose it with their app in mind."""
    assert names_only_technology(line)


@pytest.mark.parametrize(
    "line",
    [
        "A singer opens a song from a phone.",
        "People sign in with GitHub.",
        "The bookings survive a crash, because Postgres keeps them.",
        "An API key that each member can take back.",
        "Songs open from an XML file.",
        "Members sign in with OAuth, for a safer list.",
        # Only technology, and missed. Refusing these would refuse fair lines too.
        "A Docker image that the team runs.",
        "Redis for users who search.",
        # Everyday words that are also technology.
        "Tables for two.",
        "New jobs.",
        "3 sessions",
        "A better library",
        "",
        "2 or more",
    ],
)
def test_a_line_about_people_or_things_passes(line: str) -> None:
    """Naming a tool is fine beside what it does for someone."""
    assert not names_only_technology(line)


def test_the_full_spec_counts_in_the_same_words(app: Path) -> None:
    """The slider, the spec and the plan call one thing by one name."""
    text = " ".join(page(app, "SPEC.md").split())
    assert (
        "a guess at how many pieces of work it takes in all. A piece of work " in text
    )


def test_no_word_is_on_both_lists() -> None:
    """One that is could never catch a line."""
    assert not TECHNOLOGY & SOMEONE


def test_a_spec_with_such_a_size_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The message names the size, so the words can be changed there."""
    held = data(app, "spec.json")
    held["features"][0]["sizes"][3]["adds"].append("A Redis cache.")
    (app / "docs/goblin/spec.json").write_text(json.dumps(held), encoding="utf-8")

    assert spec.main(["write", "--folder", str(app)]) == 1

    assert (
        'The song list, Thorough only names technology: "A Redis cache." '
        "Say what someone could do or see then."
    ) in capsys.readouterr().err
