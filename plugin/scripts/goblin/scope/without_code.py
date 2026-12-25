"""Find the files that a chat without code wrote, which no script has read yet."""

from pathlib import Path

from goblin.decide.by_hand import has_answers_by_hand
from goblin.scope.by_hand import has_sizes_by_hand
from goblin.spec.data import spec_path
from goblin.spec.page import page_path


def list_by_hand(app: Path) -> list[str]:
    """Name each planning file that's still as such a chat wrote it.

    Raises:
        OSError: A file can't be read.
    """
    only_data = spec_path(app).is_file() and not page_path(app).is_file()
    found = {
        "DECISIONS.md": has_answers_by_hand(app),
        "spec.json": only_data,
        "SCOPE.md": has_sizes_by_hand(app),
    }
    return [name for name, is_there in found.items() if is_there]
