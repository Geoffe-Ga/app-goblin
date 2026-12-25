"""Say whether anything may be built from a spec yet.

The full spec is wide on purpose, so it's no plan until the person has set the
scope slider and said yes to what came out.
"""

from pathlib import Path

from goblin.approvals.source import ApprovalError
from goblin.approvals.store import check
from goblin.spec.data import SpecError, read_spec
from goblin.spec.page import page_path, write_page

NO = "No, nothing gets built yet. "
STILL_WIDE = "SPEC.md is still the widest version, and that isn't the plan. "
SET_THE_SCOPE = "Next: the scope slider, with the scope-slider skill."
GET_A_YES = "Next: settle that, and get their yes to SPEC.md and SCOPE.md."


def check_ready(app: Path, message: str | None) -> str:
    """Return the go-ahead for the steps after the scope.

    Args:
        app: The app's folder.
        message: The person's yes to the scope, which the caller read in chat.

    Raises:
        SpecError: It's too early. The message says why and what comes next.
        OSError: A file can't be read.
    """
    page = page_path(app)
    wide = write_page(read_spec(app))
    if not page.with_name("SCOPE.md").is_file():
        raise SpecError(f"{NO}{STILL_WIDE}{SET_THE_SCOPE}")
    # Making the full page again leaves an older SCOPE.md where it was.
    if not page.is_file() or page.read_text(encoding="utf-8") == wide:
        raise SpecError(f"{NO}{STILL_WIDE}{SET_THE_SCOPE}")
    try:
        check(app, "scope", message)
    except ApprovalError as error:
        raise SpecError(f"{NO}{error} {GET_A_YES}") from error
    return "Yes. SPEC.md holds the scope they chose and said yes to. Build only that."
