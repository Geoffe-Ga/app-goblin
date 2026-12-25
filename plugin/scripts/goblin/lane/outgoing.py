"""Check the workflows in a commit before it goes to GitHub, where they run."""

from collections.abc import Iterator
from pathlib import Path

from goblin.lane.clone import REMOTE, git
from goblin.lane.rules import RefusedError
from goblin.safety.pins import find_unpinned
from goblin.safety.quote import show_hidden
from goblin.safety.workflow_reader import UnreadableError
from goblin.safety.workflows import FOLDER, check_workflows


def refuse_workflows(clone: Path, main: str, newest: str) -> None:
    """Stop when a workflow that changed since the main branch isn't safe to send.

    The newest commit holds the same files as the folder.

    Raises:
        RefusedError: A key could get out through one, or it can't be read.
    """
    since = f"{REMOTE}/{main}...{newest}"
    changed = git(clone, "diff", "--name-only", "-z", since, "--", str(FOLDER))
    if changed:
        workflows = check_workflows(clone)
        problems = [workflows.text] if workflows.problems or workflows.unread else []
        problems += _find_loose_actions(clone, changed.split("\0"))
        if problems:
            raise RefusedError("\n".join(problems))


def _find_loose_actions(clone: Path, names: list[str]) -> Iterator[str]:
    """Name each outside action, in a workflow that changed, that isn't pinned."""
    for name in names:
        path = clone / name
        if not path.is_file():
            continue
        try:
            for action in find_unpinned(path.read_text(encoding="utf-8")):
                yield f"{show_hidden(name)}, line {action.line}: {action.reason}."
        except (OSError, UnicodeDecodeError, UnreadableError):
            yield f"{show_hidden(name)} couldn't be read, so it isn't checked."
