"""What was read somewhere stays apart from what nobody knows yet."""

import json
from pathlib import Path
from typing import Any

import pytest
import spec
from goblin.spec.data import read_spec
from goblin.spec.page import write_page
from goblin.spec.slider_export import export

from tests.spec.conftest import SKILL

KNOWN = {
    "question": "What does a text cost?",
    "answer": "One cent.",
    "source": "the price page",
    "read": "2026-12-24",
}
SAID = "What does a text cost? One cent."


def save(app: Path, held: dict[str, Any], facts: object) -> None:
    """Save a spec with these facts."""
    path = app / "docs/goblin/spec.json"
    path.write_text(json.dumps(held | {"facts": facts, "gaps": {}}), encoding="utf-8")


def parts_of(page: str) -> dict[str, str]:
    """Return the text under each heading of a page."""
    return dict(part.split("\n\n", 1) for part in page.split("\n## ")[1:])


def test_a_fact_says_where_it_was_read_and_when(app: Path, held: Any) -> None:
    """Anyone can go and check it."""
    save(app, held, [KNOWN])

    parts = parts_of(write_page(read_spec(app)))

    known = f"- {SAID} *(source: the price page, read 2026-12-24)*\n"
    assert parts["What was looked up"] == known
    assert "Not known yet" not in parts


@pytest.mark.parametrize("missing", ["source", "read"])
def test_a_fact_with_no_source_or_day_is_unknown(
    app: Path, held: Any, missing: str
) -> None:
    """Its answer is only a guess, on the page and on the slider."""
    fact = {part: words for part, words in KNOWN.items() if part != missing}
    save(app, held, [fact])
    made = read_spec(app)

    parts = parts_of(write_page(made))

    guess = "What does a text cost? The guess is: One cent."
    assert parts["Not known yet"] == f"- {guess}\n"
    assert parts["What was looked up"].startswith("Nothing. Treat what this says ")
    assert export(made, "", "")["unsure"][1:] == [guess]


def test_a_question_nobody_could_answer_is_listed(app: Path, held: Any) -> None:
    """A gap that's written down can be closed. Known facts aren't doubts."""
    save(app, held, [KNOWN, {"question": "Who pays\nfor <!-- it?"}])
    made = read_spec(app)

    parts = parts_of(write_page(made))

    assert parts["Not known yet"] == "- Who pays for \\<!-- it?\n"
    assert SAID in parts["What was looked up"]
    assert export(made, "", "")["unsure"][1:] == ["Who pays for <!-- it?"]


@pytest.mark.parametrize(
    "facts, problem",
    [
        (None, 'The spec needs "facts", a list of what was looked up.'),
        ([{"answer": "Yes."}], 'Fact 1 needs words in "question".'),
        ([KNOWN, "x"], "Fact 2 has to be an object with named parts."),
        ([KNOWN | {"source": " "}], 'Fact 1 needs words in "source".'),
        ([KNOWN | {"url": "x"}], 'Fact 1 has a part called "url", and nothing '),
        ([KNOWN | {"read": "today"}], 'Fact 1 needs "read" to be a day, like 20'),
        ([KNOWN | {"read": "20261224"}], 'Fact 1 needs "read" to be a day, like 20'),
        ([KNOWN | {"read": 20261224}], 'Fact 1 needs "read" to be a day, like 20'),
    ],
)
def test_facts_that_are_not_whole_are_refused(
    app: Path,
    held: Any,
    capsys: pytest.CaptureFixture[str],
    facts: object,
    problem: str,
) -> None:
    """The message names the fact and the part."""
    save(app, held, facts)

    assert spec.main(["write", "--folder", str(app)]) == 1
    assert problem in capsys.readouterr().err


def test_the_research_page_uses_the_specs_own_words() -> None:
    """Another name for a part would be refused by the script."""
    page = (SKILL / "references" / "research.md").read_text(encoding="utf-8")

    assert "`source` and `read`" in page
    assert "`facts`" in page
