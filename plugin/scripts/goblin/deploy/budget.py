"""Make sure that a person hears about Railway's bill before it surprises them.

Only they can set the alert, in their own account. This keeps their answer, and
the first deploy isn't finished until there is one.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.approvals.source import Yes
from goblin.deploy.record import change_live, read_live

PAGE = "https://railway.com/workspace/usage"
BUDGET = "budget"
QUESTION = f"""\
Show them this, and wait for their answer:

Railway can email you when the bill reaches an amount you pick. Your app stays up.
Open {PAGE}, press Set Usage Limits, and fill in the custom email alert under
Compute Usage. I suggest the price of your plan, so that you hear about it as soon
as the app costs more than that.

You can also set a hard limit there, of $10 or more. It's the most you'd ever pay
for running apps, and it can't be set for this app alone: when it's reached, Railway
takes everything in that workspace offline until you raise it. Leave it empty if
people rely on the app, or on another one in there.

Which amounts did you set? "No alert" is fine too."""

# Read at https://railway.com/features/usage-limits on 2026-12-24.
SMALLEST_LIMIT = 10
NOT_AN_AMOUNT = "Give each amount in whole dollars, above zero."
TOO_SMALL = (
    f"Railway takes no hard limit under ${SMALLEST_LIMIT}, so ${{}} can't be set. "
    "Ask them to look at the page again."
)
TOO_LATE = (
    "The app would go offline at ${0.hard_limit}, before the email at ${0.alert}. "
    "Ask them to set the alert lower than the limit."
)
DAMAGED = "live.json has a damaged answer about the bill. Ask again."


class BudgetError(Exception):
    """The answer can't be kept, or isn't there. The message says why."""


@dataclass(frozen=True)
class Budget:
    """What the person set on Railway, in whole dollars. None means a no."""

    alert: int | None
    hard_limit: int | None = None

    def __post_init__(self) -> None:
        """Refuse amounts that can't work.

        Raises:
            BudgetError: An amount isn't above zero, Railway doesn't take the hard
                limit, or the alert comes too late.
        """
        if any(amount is not None and amount <= 0 for amount in self._amounts()):
            raise BudgetError(NOT_AN_AMOUNT)
        if self.hard_limit and self.hard_limit < SMALLEST_LIMIT:
            raise BudgetError(TOO_SMALL.format(self.hard_limit))
        if self.alert and self.hard_limit and self.alert >= self.hard_limit:
            raise BudgetError(TOO_LATE.format(self))

    def describe(self) -> Iterator[str]:
        """Say what the person chose."""
        if self.alert:
            yield f"Railway emails them at ${self.alert}."
        else:
            yield "They don't want an email about the bill."
        if self.hard_limit:
            yield f"Everything in the workspace goes offline at ${self.hard_limit}."

    def _amounts(self) -> tuple[int | None, int | None]:
        """Return both amounts."""
        return self.alert, self.hard_limit


def save(app: Path, budget: Budget, answer: Yes) -> None:
    """Keep what the person said, and which message said it.

    Raises:
        RecordError: There's nowhere to keep it.
        OSError: The record can't be read or written.
    """
    held = {
        "alert": budget.alert,
        "hard_limit": budget.hard_limit,
        # A bare id looks like a key to the scanners that check each commit.
        "message": f"chat:{answer.message}",
    }
    change_live(app, **{BUDGET: held})


def read(app: Path) -> Budget:
    """Return what the person said.

    Raises:
        BudgetError: They haven't answered yet, or the record is damaged.
        RecordError: The whole record is damaged.
        OSError: The record can't be read.
    """
    held: Any = read_live(app).get(BUDGET)
    if held is None:
        raise BudgetError(f"There's no answer about the bill yet.\n\n{QUESTION}")
    if not isinstance(held, dict):
        raise BudgetError(DAMAGED)
    return Budget(_amount(held, "alert"), _amount(held, "hard_limit"))


def _amount(held: dict[str, Any], name: str) -> int | None:
    """Return one amount. Anyone can edit the record, so check it."""
    amount = held.get(name)
    # True is a whole number to Python, and no amount.
    if amount is None or (isinstance(amount, int) and not isinstance(amount, bool)):
        return amount
    raise BudgetError(DAMAGED)
