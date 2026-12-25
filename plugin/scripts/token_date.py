"""Write down the day the review token was made, so its end can be told in time.

    token_date.py --folder CLONE                    it was made today
    token_date.py --folder CLONE --made 2027-03-01  it was made on that day

CLONE is a clone of the app's repo. Never pass the token itself. Exit codes: 0 done,
1 the day can't be written down, and why, 2 wrong command.
"""

import argparse
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from goblin.setup.choices import SetupError
from goblin.setup.expiry import save_made

WRONG_DAY = "write the day like 2027-03-01"


def a_day(text: str) -> date:
    """Accept a day. What was typed isn't repeated, because it can be the token."""
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(WRONG_DAY) from None


def main(argv: list[str] | None = None, today: date | None = None) -> int:
    """Write the day into the clone."""
    today = today or datetime.now(UTC).date()
    parser = argparse.ArgumentParser(
        description="Write down the day the review token was made."
    )
    parser.add_argument("--folder", type=Path, required=True, help="a clone of the app")
    parser.add_argument(
        "--made", type=a_day, default=today, help="the day, like 2027-03-01"
    )
    options = parser.parse_args(argv)
    try:
        page = save_made(options.folder, options.made, today)
    except (SetupError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Wrote {page}. Commit it with the pull request that's open.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
