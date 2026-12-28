"""Keep each account's list of repos, and the counts and questions for those alone.

The list is the gate. Nothing can be stored for a repo that isn't on it, and taking a
repo off deletes everything held for it in the same step.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from drain_board.reports import KEEP_HOURS, MAX_REPOS, Question, RepoReport

# A new repo's past, filled in at the first check: two weeks and a day to spare.
FIRST_LOOK_HOURS = 15 * 24
# Hours that are counted again, because GitHub's search can lag behind.
LOOK_AGAIN_HOURS = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
    id INTEGER PRIMARY KEY,
    account TEXT NOT NULL,
    repo TEXT NOT NULL COLLATE NOCASE,
    open INTEGER,
    checked INTEGER,
    UNIQUE (account, repo)
);
CREATE TABLE IF NOT EXISTS hours (
    repo_id INTEGER NOT NULL REFERENCES repos (id) ON DELETE CASCADE,
    hour INTEGER NOT NULL,
    filed INTEGER NOT NULL,
    closed INTEGER NOT NULL,
    PRIMARY KEY (repo_id, hour)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS questions (
    repo_id INTEGER NOT NULL REFERENCES repos (id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    app TEXT NOT NULL,
    web TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS questions_by_repo ON questions (repo_id);
CREATE TABLE IF NOT EXISTS started (once INTEGER PRIMARY KEY CHECK (once = 1));
"""


class NotOnTheListError(Exception):
    """A report names a repo that the person didn't add. Nothing of it was kept."""


class ListFullError(Exception):
    """The list has no room for another repo."""


@dataclass(frozen=True)
class Repo:
    """One repo on the list, with what's known about it."""

    repo: str
    open: int | None
    """None until the first check."""
    checked: int | None
    """When Duet last counted, in seconds since 1970."""
    hours: tuple[tuple[int, int, int], ...] = ()
    questions: tuple[Question, ...] = ()


class Store:
    """One SQLite file for all accounts. Every question names the account."""

    def __init__(self, file: Path) -> None:
        """Make the tables if they aren't there yet."""
        self._file = file
        with self._open() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        """Open the file for one step, which is kept whole or not at all."""
        db = sqlite3.connect(self._file, timeout=5, isolation_level=None)
        try:
            db.execute("PRAGMA foreign_keys = ON")
            # What's deleted is overwritten, not only marked as free.
            db.execute("PRAGMA secure_delete = ON")
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
            if db.in_transaction:
                db.execute("COMMIT")
        finally:
            db.close()

    def start(self, account: str, repos: tuple[str, ...]) -> None:
        """Put the owner's first repos on the list, once in the life of this file.

        They go to the first account that comes in. Taken off, they stay off.
        """
        with self._open() as db:
            if db.execute("SELECT 1 FROM started").fetchone():
                return
            db.execute("INSERT INTO started VALUES (1)")
            db.executemany(
                "INSERT OR IGNORE INTO repos (account, repo) VALUES (?, ?)",
                [(account, repo) for repo in repos],
            )

    def add(self, account: str, repo: str) -> bool:
        """Put a repo on the list. False if it was there already."""
        with self._open() as db:
            held = db.execute(
                "SELECT repo FROM repos WHERE account = ?", (account,)
            ).fetchall()
            if any(name.lower() == repo.lower() for (name,) in held):
                return False
            if len(held) >= MAX_REPOS:
                raise ListFullError
            db.execute(
                "INSERT INTO repos (account, repo) VALUES (?, ?)", (account, repo)
            )
            return True

    def remove(self, account: str, repo: str) -> bool:
        """Take a repo off the list, with all that's held for it."""
        with self._open() as db:
            gone = db.execute(
                "DELETE FROM repos WHERE account = ? AND repo = ?", (account, repo)
            )
            return gone.rowcount > 0

    def due(self, account: str, now: int) -> list[tuple[str, int]]:
        """List each repo with the hour to count from. `now` is the current hour.

        The first check of a day counts the whole two weeks again. An issue that was
        reopened or relabeled since would otherwise stay in the past as it was.
        """
        with self._open() as db:
            rows = db.execute(
                "SELECT repo, checked FROM repos WHERE account = ? ORDER BY repo",
                (account,),
            ).fetchall()
        first = now - FIRST_LOOK_HOURS
        return [
            (
                repo,
                (
                    first
                    if checked is None or checked // 86400 != now // 24
                    else max(first, checked // 3600 - LOOK_AGAIN_HOURS)
                ),
            )
            for repo, checked in rows
        ]

    def save(self, account: str, reports: tuple[RepoReport, ...], seconds: int) -> None:
        """Keep a report whole, or none of it if one repo isn't on the list."""
        with self._open() as db:
            ids = []
            for report in reports:
                found = db.execute(
                    "SELECT id FROM repos WHERE account = ? AND repo = ?",
                    (account, report.repo),
                ).fetchone()
                if found is None:
                    raise NotOnTheListError
                ids.append(found[0])
            for repo_id, report in zip(ids, reports, strict=True):
                self._save_one(db, repo_id, report, seconds)

    @staticmethod
    def _save_one(
        db: sqlite3.Connection, repo_id: int, report: RepoReport, seconds: int
    ) -> None:
        """Replace what this report speaks for, and leave the hours before it."""
        db.execute(
            "UPDATE repos SET open = ?, checked = ? WHERE id = ?",
            (report.open, seconds, repo_id),
        )
        db.execute(
            "DELETE FROM hours WHERE repo_id = ? AND (hour >= ? OR hour < ?)",
            (repo_id, report.start, seconds // 3600 - KEEP_HOURS),
        )
        db.executemany(
            "INSERT INTO hours VALUES (?, ?, ?, ?)",
            [(repo_id, *row) for row in report.hours if row[1] or row[2]],
        )
        if report.questions is None:
            return
        db.execute("DELETE FROM questions WHERE repo_id = ?", (repo_id,))
        db.executemany(
            "INSERT INTO questions VALUES (?, ?, ?, ?)",
            [(repo_id, q.text, q.app, q.web) for q in report.questions],
        )

    def read(self, account: str) -> list[Repo]:
        """Read everything held for one account, by the repo's name."""
        with self._open() as db:
            repos = db.execute(
                "SELECT id, repo, open, checked FROM repos WHERE account = ? "
                "ORDER BY repo",
                (account,),
            ).fetchall()
            return [
                Repo(
                    repo=repo,
                    open=still_open,
                    checked=checked,
                    hours=tuple(
                        db.execute(
                            "SELECT hour, filed, closed FROM hours WHERE repo_id = ? "
                            "ORDER BY hour",
                            (repo_id,),
                        )
                    ),
                    questions=tuple(
                        Question(*row)
                        for row in db.execute(
                            "SELECT text, app, web FROM questions WHERE repo_id = ? "
                            "ORDER BY rowid",
                            (repo_id,),
                        )
                    ),
                )
                for repo_id, repo, still_open, checked in repos
            ]
