"""A size that needs a database costs more each month, and the forecast says why."""

import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import cost_note
import forecast
import pytest
from goblin.scope.choices import Choice
from goblin.scope.costs import Price, read_price, write_costs
from goblin.scope.forecast import Pace
from goblin.scope.forecast_page import Basis, write_forecast
from goblin.spec.data import Spec, SpecError, read_spec

from tests.github.conftest import fake_github, key
from tests.github.fake import FakeGitHub
from tests.scope import finished
from tests.scope.conftest import data

__all__ = ["fake_github", "key"]

PRICES = {
    "railway": Price("Hosting", 5, 10, "The plan is $5.", "https://a.example"),
    "database": Price("A database", 0, 4, "It stays on.", "https://b.example"),
}
PACE = Pace(0.5, 1, epics=5, held=4, smallest=3, largest=8)
EXTRA = "adds $0 to $4 a month (a database)"


def needs(app: Path, feature: int, size: int, uses: Any = ("database",)) -> Spec:
    """Let one size of a feature run on something, and return the spec."""
    held = data(app, "spec.json")
    held["features"][feature]["sizes"][size]["uses"] = uses
    text = json.dumps(held)
    (app / "docs/goblin/spec.json").write_text(text, encoding="utf-8")
    return read_spec(app)


def costs_of(spec: Spec, stop: str) -> list[str]:
    """Return what the app costs with every feature at one size."""
    return [*write_costs(_all_at(spec, stop), PRICES)]


def _all_at(spec: Spec, stop: str) -> list[Choice]:
    """Return a choice of the same size for every feature."""
    return [Choice(each, stop) for each in spec.features]


def test_a_size_that_needs_a_database_costs_more(app: Path) -> None:
    """So does every bigger one, because it holds the smaller ones."""
    spec = needs(app, 0, 1)

    before, *_ = costs_of(spec, "Skeletal")
    after, _, why = costs_of(spec, "Lean")

    assert before.startswith("Once it's online, about **$5 to $10 a month**.")
    assert after.startswith("Once it's online, about **$5 to $14 a month**.")
    assert why == (
        "- A database: $0 to $4 a month, for The song list. It stays on. "
        "Read at https://b.example."
    )
    assert costs_of(spec, "Bloated")[0] == after


def test_two_features_share_one_database(app: Path) -> None:
    """Nobody pays for it twice."""
    needs(app, 0, 1)
    spec = needs(app, 1, 0)

    total, _, why = costs_of(spec, "Solid")

    assert "**$5 to $14 a month**" in total
    assert "for The song list and Signing in." in why


def without_a_server(app: Path) -> None:
    """Say that this app runs in a page, and nothing has to stay online for it."""
    held = data(app, "spec.json") | {"own_server": False}
    (app / "docs/goblin/spec.json").write_text(json.dumps(held), encoding="utf-8")


def test_an_app_without_a_server_pays_for_none(app: Path) -> None:
    """A bill that never comes would scare people off an app that's free to run."""
    without_a_server(app)

    page = write_forecast(app, read_spec(app), Basis(None, 0, PRICES))

    assert "the app needs no server of its own, so nothing is paid" in page
    assert "leaves out your Claude plan" in page
    assert "$" not in page
    assert _row(page) == ["nothing extra"] * 5


@pytest.mark.parametrize(
    ("uses", "total", "extra"),
    [
        (["railway"], "$5 to $10", "adds $5 to $10 a month (hosting)"),
        (["database"], "$5 to $14", f"adds $5 to $10 a month (hosting), {EXTRA}"),
    ],
)
def test_the_size_that_brings_a_server_brings_its_price(
    app: Path, uses: list[str], total: str, extra: str
) -> None:
    """A database has to run somewhere too, so it never comes without one."""
    without_a_server(app)
    spec = needs(app, 0, 2, uses)

    costs = [*write_costs(_all_at(spec, "Solid"), PRICES, has_server=False)]

    assert f"**{total} a month**" in costs[0]
    assert "- Hosting: $5 to $10 a month, for The song list. The plan" in costs[1]
    page = write_forecast(app, spec, Basis(None, 0, PRICES))
    assert _row(page) == [*["nothing extra"] * 2, *[extra] * 3]


@pytest.mark.parametrize(
    ("server", "said"),
    [
        ("no", 'needs "own_server" to be true or false'),
        (True, "A size uses railway, and the app has a server at every size."),
    ],
)
def test_the_part_about_the_server_has_to_fit(
    app: Path, server: object, said: str
) -> None:
    """Otherwise the price would be counted twice, or not at all."""
    without_a_server(app)
    needs(app, 0, 1, ["railway"])
    held = data(app, "spec.json") | {"own_server": server}
    (app / "docs/goblin/spec.json").write_text(json.dumps(held), encoding="utf-8")

    with pytest.raises(SpecError, match=re.escape(said)):
        read_spec(app)


def test_the_table_says_it_beside_the_time(app: Path) -> None:
    """Each size shows both, and the smallest has no database yet."""
    spec = needs(app, 0, 1)
    row = _row(write_forecast(app, spec, Basis(PACE, 5, PRICES)))

    first, second, *_ = row
    assert "month" not in first
    assert second.endswith(f" days, {EXTRA}")


def test_without_a_time_there_is_still_a_price(app: Path) -> None:
    """Someone's first app has no history, and the bill comes anyway."""
    page = write_forecast(app, needs(app, 0, 1), Basis(None, 0, PRICES))

    assert "There's too little to go on for a time." in page
    assert _row(page) == ["nothing extra", *[EXTRA] * 4]


def test_without_either_there_is_no_table(app: Path) -> None:
    """The reasons are all there is to say."""
    page = write_forecast(app, read_spec(app), Basis(None, 0, None, "Old prices."))

    assert page.endswith("\n\nOld prices.")
    assert "|" not in page


def _row(page: str) -> list[str]:
    """Return the cells about the song list."""
    row = next(line for line in page.splitlines() if line.startswith("| The song"))
    return row.strip("| ").split(" | ")[1:]


@pytest.mark.parametrize("uses", ["database", ["Database"], ["redis"], [1], {}])
def test_a_size_can_only_name_what_has_a_price(app: Path, uses: Any) -> None:
    """A typo would hide a cost."""
    with pytest.raises(SpecError, match='needs "uses" to be a list with any of these'):
        needs(app, 0, 1, uses)


def test_what_a_size_runs_on_changes_no_choice(app: Path) -> None:
    """The person chose what it does. A price that's added later isn't a new spec."""
    before = read_spec(app).version

    assert needs(app, 0, 1).version == before


@pytest.mark.parametrize(
    "line", ["", "$5 a month.", "$0 to $4.", "About $0 to $4. So."]
)
def test_a_price_needs_a_range_and_a_reason(line: str) -> None:
    """Anything else can't be added up."""
    with pytest.raises(SpecError, match=r'"A database" in costs\.md needs "Adds'):
        read_price("A database", line, "")


def test_the_real_prices_can_be_read() -> None:
    """Each one has a source with its day, and a database adds something."""
    prices, problem = forecast.find_prices(newest())

    assert problem == ""
    assert prices
    assert [*prices] == ["railway", "database"]
    assert prices["database"].high > 0
    for price in prices.values():
        assert price.low <= price.high
        assert re.fullmatch(r"https://\S+ \(\d{4}-\d\d-\d\d\)", price.source)


def test_the_command_puts_the_real_prices_in_the_page(
    fake: FakeGitHub,
    _key: None,
    app: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The day is the newest price's, so an old price can't break this later."""
    needs(app, 0, 1)
    finished.finish_an_epic(fake)
    real = forecast.find_prices
    monkeypatch.setattr(forecast, "find_prices", lambda _today: real(newest()))
    prices, _ = real(newest())
    assert prices
    database = prices["database"]
    capsys.readouterr()

    assert forecast.main(["show", "--folder", str(app)], api=fake.url) == 0

    page = capsys.readouterr().out
    extra = f"adds ${database.low} to ${database.high} a month (a database)"
    assert _row(page) == ["nothing extra", *[extra] * 4]
    assert f"Read at {database.source}." in page


def test_an_old_price_is_never_used() -> None:
    """The page it was read at is named, so somebody can read it again."""
    prices, problem = forecast.find_prices(newest() + timedelta(days=91))

    assert prices is None
    assert problem.startswith("There's no forecast of the costs.\n")
    assert "Read it again" in problem


def test_a_missing_price_is_a_mistake(tmp_path: Path) -> None:
    """It would read as free."""
    page = cost_note.COSTS.read_text(encoding="utf-8")
    costs = tmp_path / "costs.md"
    costs.write_text(page.split("## A database")[0], encoding="utf-8")

    with pytest.raises(cost_note.CostError, match="no note about 'database'"):
        forecast.find_prices(newest(), costs)


def newest() -> date:
    """Return the day the newest price was read, so time can't break a test."""
    notes = cost_note.read_notes(cost_note.COSTS.read_text(encoding="utf-8"))
    return max(source.day for note in notes.values() for source in note.sources)
