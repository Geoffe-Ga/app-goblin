"""The interview's own words pick the starting point, and the person chooses."""

import json
import re
from pathlib import Path

import design
import pytest
from goblin.design.starters import STARTERS, kinds
from goblin.design.suggest import ENDING, SuggestError, describe_fits, suggest
from goblin.interview.answers import ANSWERED, TOPICS
from goblin.state.look import WAITING

FIRST = "What it must do first"
IDEAS = {
    "shop": "People buy my candles and pay by card.",
    "booking": "Clients book an appointment at my salon.",
    "community": "Neighbors join a group and chat.",
    "tool": "I track my hours and send invoices.",
    "content": "People read a recipe and watch the video.",
}


# Every word that a kind looks for, the way people write it.
EXAMPLES = {
    "shop": """A shop, for shopping. Stores sell what they sold and buy what they
        bought: orders, products and prices in a basket or a cart. At checkout
        people pay, and once it's paid we ship it. Shipping and delivery take a
        day, we deliver from stock, and refunds are easy.""",
    "booking": """Book an appointment. Reserve a table or keep on reserving,
        schedule a visit, and see what's scheduled. A slot for a lesson, a class
        or two classes in the clinic or salon. The calendar shows who cancels and
        what was cancelled.""",
    "community": """Members of clubs, neighbors or neighbours, in groups. They
        post, chat, keep chatting, talk, share and go on sharing. Comment, make
        friends, meet, join events, reply. One gets replies from communities or a
        community of volunteers.""",
    "tool": """Track and log. I logged a record in a spreadsheet. Staff have jobs,
        tasks and an invoice each. Invoicing, reports, lists, hours. Calculate or
        keep calculating, plan, go on planning. One inventory or two inventories,
        and reminders.""",
    "content": """Read articles, a story or stories, recipes, a podcast, episodes
        and videos. She watches, they watch and listen. A newsletter or a blog, with
        blogging. Publish it, and he publishes too: guides, courses, essays. Write,
        go on writing, it's written.""",
}


def idea(answers: dict[str, str], heading: str = ANSWERED) -> str:
    """Return an IDEA.md with these answers in it."""
    lines = (
        f"- **A{place}. {topic}:** {text}"
        for place, (topic, text) in enumerate(answers.items(), 1)
    )
    return "\n".join(("# Our app", "", "An idea.", "", heading, "", *lines, ""))


@pytest.mark.parametrize("kind", kinds())
def test_what_they_want_first_opens_the_set_for_it(kind: str) -> None:
    """A shop idea opens the shop set, and so on for each."""
    best, *others = suggest(idea({FIRST: IDEAS[kind]}))

    assert best.kind == kind
    assert best.answers == ["A1"]
    assert len({best.kind, *(other.kind for other in others)}) == 3


def test_what_comes_first_beats_what_is_said_more_often() -> None:
    """A salon that also sells shampoo is a booking app."""
    told = {
        "Who it's for": "People who buy shampoo.",
        FIRST: "Book an appointment.",
        "What done looks like": "They pay at checkout.",
    }

    best = suggest(idea(told))[0]

    assert (best.kind, best.score, best.answers) == ("booking", 6, ["A2"])


@pytest.mark.parametrize(
    ("text", "score"),
    [
        ("Sell mugs.", 3),
        ("Sell mugs, sell plates, SELL.", 3),
        ("Sell and ship mugs.", 6),
    ],
)
def test_each_word_counts_once_in_an_answer(text: str, score: int) -> None:
    """Saying it again doesn't make it more so. A second word does."""
    assert suggest(idea({FIRST: text}))[0].score == score


def test_what_it_must_never_do_points_nowhere() -> None:
    """An app that never sells anything isn't a shop."""
    told = {FIRST: "Make people smile.", "What it must never do": "Sell or ship."}

    assert suggest(idea(told))[0].kind == "tool"


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Listening on a tablet.", "tool"),
        ("Use it on a tablet.", "booking"),
        ("A classic look.", "booking"),
        ("Login with a logo.", "tool"),
        ("Get ready.", "content"),
        ("Take a plane.", "tool"),
    ],
)
def test_a_word_that_only_starts_the_same_points_nowhere(text: str, kind: str) -> None:
    """Listen isn't a list."""
    pointed = [found.kind for found in suggest(idea({FIRST: text})) if found.score]

    assert kind not in pointed


@pytest.mark.parametrize("kind", kinds())
def test_every_word_to_look_for_is_plain(kind: str) -> None:
    """A word with a typo in it would never be found."""
    held = json.loads((STARTERS / kind / "starter.json").read_text("utf-8"))

    assert all(re.fullmatch(r"[a-z]{3,}", word) for word in held["fits"])
    assert len(held["fits"]) == len({*held["fits"]})
    for word in held["fits"]:
        assert re.search(rf"\b{word}{ENDING}\b", EXAMPLES[kind], re.IGNORECASE), word


@pytest.mark.parametrize(
    "text",
    [
        "# Our app\n",
        idea({FIRST: "Sell candles."}, WAITING),
        idea({}),
        f"# Our app\n\n{ANSWERED}\n\n## Later\n\n- **A1. {FIRST}:** Sell candles.\n",
    ],
)
def test_nothing_is_suggested_before_they_agree(text: str) -> None:
    """A guess that waits for a yes isn't their word yet."""
    with pytest.raises(SuggestError, match="Finish the interview first"):
        suggest(text)


def test_a_file_from_windows_reads_the_same() -> None:
    """Its lines end in another way."""
    text = idea({FIRST: "Sell candles."}).replace("\n", "\r\n")

    assert suggest(text)[0].kind == "shop"


def test_it_says_why_and_shows_two_others() -> None:
    """The person can see the reason, and choose another."""
    said = [*describe_fits(suggest(idea({FIRST: "Sell mugs. Buyers PAY online."})))]

    assert said[0] == "Start with: shop"
    assert 'Why: they said "buyers", "pay", "sell" (A1).' in said
    assert sum(line.startswith("- ") for line in said) == 2
    assert said[-1].endswith("let the person choose.")


def test_two_that_fit_as_well_bring_a_question() -> None:
    """A tie is theirs to break."""
    said = "\n".join(describe_fits(suggest(idea({FIRST: "Sell mugs, book a time."}))))

    assert "shop fits as well. Ask what people open the app for first." in said


def test_with_nothing_to_go_on_it_says_so() -> None:
    """The plainest one is a start, not a reading of their mind."""
    said = "\n".join(describe_fits(suggest(idea({FIRST: "Make people smile."}))))

    assert said.startswith("Start with: tool")
    assert "Why: nothing they said points to one" in said
    assert "fits as well" not in said


def test_the_command_reads_the_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It finds the interview in the app's folder."""
    plan = tmp_path / "docs" / "goblin"
    plan.mkdir(parents=True)
    told = dict.fromkeys(TOPICS, "Not yet.") | {FIRST: IDEAS["shop"]}
    (plan / "IDEA.md").write_text(idea(told), encoding="utf-8")

    assert design.main(["suggest", "--folder", str(tmp_path)]) == 0
    assert capsys.readouterr().out.startswith("Start with: shop\n")


def test_the_command_says_what_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """There may be no interview yet."""
    assert design.main(["suggest", "--folder", str(tmp_path)]) == 1
    assert "IDEA.md" in capsys.readouterr().err
