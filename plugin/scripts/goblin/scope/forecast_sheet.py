"""Put the forecast in the scope slider's input, so the page moves it with the sliders.

The page works out the times and the costs itself. It gets the pace, the prices and
which size needs what, and the words that say what all of it rests on.
"""

import json
from pathlib import Path
from typing import Any

from goblin.decide.page import write_data, write_together
from goblin.scope.costs import NOT_IN_IT, Prices
from goblin.scope.forecast import say_too_few
from goblin.scope.forecast_page import Basis
from goblin.spec.data import Spec, SpecError
from goblin.spec.uses import HOSTING


def add_forecast(path: Path, spec: Spec, basis: Basis) -> None:
    """Add the forecast to a sheet, in place of the one it may have.

    Raises:
        SpecError: The sheet isn't made from this spec as it is now.
        OSError: It can't be read or written.
    """
    try:
        sheet = json.loads(path.read_text(encoding="utf-8"))
        is_ours = sheet["work"].endswith(f", version {spec.version}")
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        raise SpecError(f"{path} isn't a sheet for the scope slider.") from error
    if not is_ours:
        raise SpecError(
            f"{path} isn't made from the spec as it is now. Make it again with spec.py "
            "slider, and then add the forecast."
        )
    write_together({path: write_data(sheet | _build(spec, sheet["features"], basis))})


def _build(spec: Spec, features: list[Any], basis: Basis) -> dict[str, Any]:
    """Return the parts of the sheet that a forecast changes."""
    pace, prices = basis.pace, basis.prices
    says = [pace.say_basis() if pace else say_too_few(basis.epics)]
    forecast: dict[str, Any] = {"basis": says}
    if pace:
        forecast["days"] = {"low": pace.low, "high": pace.high}
    if prices:
        forecast["monthly"] = _list_prices(prices, has_server=spec.has_server)
    says.append(NOT_IN_IT if prices else basis.no_prices)
    needs = {
        feature.id: [size.uses if prices else () for size in feature.sizes]
        for feature in spec.features
    }
    return {
        "forecast": forecast,
        "features": [
            feature | {"levels": _mark(feature["levels"], needs[feature["id"]])}
            for feature in features
        ],
    }


def _list_prices(prices: Prices, *, has_server: bool) -> list[dict[str, Any]]:
    """Return each price the way the slider reads it."""
    return [
        {
            "id": step,
            "name": price.name,
            "low": price.low,
            "high": price.high,
            "why": price.explain(),
        }
        | ({"always": True} if step == HOSTING and has_server else {})
        for step, price in prices.items()
    ]


def _mark(levels: list[Any], needs: list[tuple[str, ...]]) -> list[Any]:
    """Say at each size what it's the first to need."""
    plain = [
        {part: level[part] for part in level if part != "uses"} for level in levels
    ]
    return [
        level | ({"uses": [*uses]} if uses else {})
        for level, uses in zip(plain, needs, strict=True)
    ]
