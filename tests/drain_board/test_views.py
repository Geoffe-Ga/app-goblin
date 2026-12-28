"""The card's blocks, its choice of repos, and its words."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from drain_board import views
from drain_board.reports import Question
from drain_board.store import Repo

NOW = datetime(2026, 1, 15, 20, 7, tzinfo=UTC)
HOUR = int(NOW.timestamp()) // 3600
PACIFIC = ZoneInfo("America/Los_Angeles")
ASK = Question("Is the kettle on?", "aibo://task/a", "https://claude.ai/code/session_a")


def repo(name: str, count: int | None = 5, **more: object) -> Repo:
    """Make a repo that was just counted."""
    return Repo(name, count, None, **more)  # type: ignore[arg-type]


def test_blocks_follow_the_persons_clock() -> None:
    # 12:07 PM in Los Angeles: the block from noon to 4 PM, which ends at midnight UTC.
    ends = views.block_ends(NOW, PACIFIC, 3)
    assert [datetime.fromtimestamp(e * 3600, UTC).hour for e in ends] == [16, 20, 0]


def test_blocks_stay_put_when_the_clocks_change() -> None:
    # The clocks go forward at 2 AM on March 8, so that night's first block has 3 hours.
    ends = views.block_ends(datetime(2026, 3, 8, 20, tzinfo=UTC), PACIFIC, 5)
    walls = [datetime.fromtimestamp(e * 3600, PACIFIC).hour for e in ends]
    assert walls == [0, 4, 8, 12, 16]
    assert ends[1] - ends[0] == 3


def test_the_past_is_worked_back_from_todays_count() -> None:
    one = repo("you/a", 5, hours=((HOUR - 9, 2, 0), (HOUR, 1, 3)))
    ends = [HOUR - 9, HOUR - 8, HOUR, HOUR + 1]
    # 5 now; 7 before 1 was filed and 3 closed; 5 before 2 more were filed.
    assert views.open_at(one, ends) == [5, 7, 7, 5]


def test_the_card_takes_the_three_busiest_of_the_last_day() -> None:
    repos = [
        repo("you/quiet", 90),
        repo("you/last-week", 1, hours=((HOUR - 50, 9, 9),)),
        repo("you/busy", 2, hours=((HOUR - 1, 0, 4),), questions=(ASK, ASK)),
        repo("you/busier", 3, hours=((HOUR - 2, 6, 1),)),
        repo("you/just-added", None),
    ]
    card = views.card(repos, NOW, PACIFIC)
    names = [r["name"] for r in card["repos"]]
    assert names == ["busier", "busy", "last-week"]
    assert (card["repos"][1]["closed"], card["repos"][1]["asks"]) == (4, 2)
    assert len(card["repos"][0]["blocks"]) == views.CARD_BLOCKS
    assert (card["listed"], card["waiting"]) == (5, 2)


def test_the_last_day_is_24_hours_with_the_one_that_is_running() -> None:
    hourly = tuple((HOUR - ago, 0, 1) for ago in range(30, -1, -1))
    card = views.card([repo("you/a", 1, hours=hourly)], NOW, PACIFIC)
    assert card["repos"][0]["closed"] == 24


def test_owners_show_only_where_two_names_match() -> None:
    names = views.short_names([repo("a/kit"), repo("b/Kit"), repo("a/tea")])
    assert names == {"a/kit": "a/kit", "b/Kit": "b/Kit", "a/tea": "tea"}


def test_the_words_say_what_the_card_shows() -> None:
    def say(*repos: Repo) -> str:
        return views.summary(views.card(list(repos), NOW, PACIFIC))

    assert "No repos are on the list yet" in say()
    assert "nothing is counted yet" in say(repo("you/a", None))
    quiet = say(repo("you/a", 5, hours=((HOUR, 0, 2),)))
    assert quiet.startswith("a 5 open (2 closed in 24 hours). Nothing waits on the")
    assert "1 question waits" in say(repo("you/a", questions=(ASK,)))
    assert "2 questions wait" in say(repo("you/a", questions=(ASK, ASK)))


def test_a_zone_nobody_knows_counts_as_utc() -> None:
    assert views.zone_of("Moon/Tranquility") is UTC
    assert views.zone_of("../etc/passwd") is UTC
    assert views.moment(None) is None
