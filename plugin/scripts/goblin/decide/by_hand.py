"""Read the answers that a chat without code wrote down in DECISIONS.md.

It writes them in the form that the sheet's page copies, so they're read as
strictly as a pasted block. Other words in the file are handed back.
"""

from pathlib import Path

from goblin.decide.block import START, Answers, find_sheet_id, read_block
from goblin.decide.page import TITLE, decisions_path, read_page
from goblin.decide.record import save
from goblin.decide.sheet import read_sheet


def has_answers_by_hand(app: Path) -> bool:
    """Say whether DECISIONS.md is still as a chat without code wrote it."""
    page = decisions_path(app)
    if not page.is_file():
        return False
    lines = page.read_text(encoding="utf-8", errors="replace").split("\n")
    return any(START.fullmatch(line.strip()) for line in lines)


def take_answers(app: Path) -> Answers:
    """Make the page anew from the answers in it, and return them.

    Raises:
        DamagedBlockError: They aren't whole. The message names the line.
        DecisionsError: The sheet isn't there, or can't be read.
        OSError: A file can't be read or written.
    """
    text = read_page(app)
    sheet = read_sheet(app, find_sheet_id(text))
    answers = read_block(text, sheet)
    save(app, sheet, answers, page=TITLE)
    return answers
