"""Add checks next to what an app has, and prove that they run.

Nothing that's there is ever replaced. A file of the app's own in the same place gets
a neighbor with another name.

A gate can look finished and never run. So a check that has to fail is planted on a
branch that nobody merges, and only GitHub's own answer counts as proof.
"""

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import count
from pathlib import Path
from typing import Any

from goblin.github.checks import FAILED, PASSED, read_checks, read_log
from goblin.github.client import Client
from goblin.limits import fill_limits
from goblin.rescue.repair.behavior import CHECK, HOME, read_record, write_record
from goblin.rescue.repair.replay import STRANGER
from goblin.safety.secrets import git

TEMPLATE = Path(__file__).parents[4] / "templates" / "rescue" / "checks.yml.tmpl"
WORKFLOWS = ".github/workflows"
USUAL = ("main", "master")
FILE = "goblin-checks"
NAME = "Goblin checks"
GITHUBS_OWN = "github-actions"
# One line, with nothing that GitHub would fill in.
COMMAND = re.compile(r"(?!.*\$\{\{)[ -~]{1,300}")
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}")
PYTHON = re.compile(r"3\.\d{1,2}")
LOG_LINES = 5000

PLANTED = {
    "who": STRANGER,
    "request": "GET /goblin-planted-this-to-fail",
    # No app answers with this, so the check can't pass by luck.
    "gets": {"status": 299, "data": None, "other": False},
}

NO_RECORD = "Write down what the app does first, with record."
ON_MAIN = "You're on {}. Make a branch first, like git switch -c rescue/checks."
WHICH_MAIN = "Say which branch people use, with --main-branch."
NO_BRANCH = "This isn't on a branch. Make one first, like git switch -c rescue/checks."
BAD_COMMAND = "Each command is one line of plain text."
BAD_BRANCH = "The main branch has a name this can't use."
BAD_PYTHON = "Write the version of Python like 3.13."
OUTSIDE = f"{WORKFLOWS} leads outside the app, so nothing was written."
ALREADY = "The failing check is planted already."

NEVER_RAN = (
    "The checks never ran on {}. Look at the repo's Actions page: they may be turned "
    "off, or wait for someone to allow them."
)
STILL_RUNNING = "The checks on {} are still running. Ask again when they're done."
NOT_CAUGHT = (
    "The planted check failed nothing on {}, so the gate is open. Don't use it."
)
OTHER_REASON = (
    "The checks on {} failed before they got to the planted one. Read the log, and fix "
    "that first."
)
NOT_CLEAN = "The checks fail on {} too, where nothing is planted. Fix that first."
PROVED = (
    "The gate runs: GitHub stopped {} for the check that was planted, and let {} "
    "through. Close the planted pull request without merging it, and delete its branch."
)


class ChecksError(Exception):
    """The checks aren't there, or don't work. The message says why."""


@dataclass(frozen=True)
class Checks:
    """What differs from one app to the next."""

    app_name: str
    main_branch: str = "main"
    python: str = "3.13"
    # What a fresh computer needs before a copy of the app can start.
    install: tuple[str, ...] = ()
    # Checks that the app had already, like npm test.
    run: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Refuse what could change the meaning of the workflow.

        Raises:
            ChecksError: A part isn't plain.
        """
        for pattern, values, problem in (
            (BRANCH, [self.main_branch], BAD_BRANCH),
            (PYTHON, [self.python], BAD_PYTHON),
            (COMMAND, [*self.install, *self.run], BAD_COMMAND),
        ):
            if not all(map(pattern.fullmatch, values)):
                raise ChecksError(problem)


def add_checks(app: Path, checks: Checks) -> tuple[str, str]:
    """Write the workflow that runs the checks, and return its file and its title.

    Raises:
        ChecksError: The app isn't ready for it. Nothing was written.
        GitError: Git can't say which branch this is.
        OSError: A file can't be read or written.
    """
    refuse_main(app, checks.main_branch)
    if not (app / HOME / CHECK).is_file():
        raise ChecksError(NO_RECORD)
    folder = app / WORKFLOWS
    if not folder.resolve().is_relative_to(app.resolve()):
        raise ChecksError(OUTSIDE)
    name, title, text = _find_place(app, checks)
    folder.mkdir(parents=True, exist_ok=True)
    (app / name).write_bytes(text.encode())
    return name, title


def find_main(app: Path) -> str:
    """Return the branch that people use, going by what git knows of the repo.

    Raises:
        ChecksError: Git doesn't know, so somebody has to say.
        GitError: Git can't be asked.
    """
    place = "refs/remotes/origin/HEAD"
    named = git(app, "for-each-ref", "--format=%(symref:lstrip=3)", place).split()
    here = git(app, "branch", "--format=%(refname:short)", "--list", *USUAL).split()
    # A copy from GitHub knows it. In another repo, one of the usual names will do.
    if not named and len(here) != 1:
        raise ChecksError(WHICH_MAIN)
    return [*named, *here][0]


def refuse_main(app: Path, main_branch: str) -> None:
    """Stop on the main branch, because people may be using what's on it.

    Raises:
        ChecksError: This is the main branch, or no branch at all.
        GitError: Git can't say.
    """
    branch = git(app, "branch", "--show-current").strip()
    if not branch:
        raise ChecksError(NO_BRANCH)
    if branch == main_branch:
        raise ChecksError(ON_MAIN.format(branch))


def plant(app: Path, main_branch: str) -> str:
    """Add a check that has to fail to this branch, and return what comes next.

    Raises:
        BehaviorError: What's written down isn't App Goblin's.
        ChecksError: This is the main branch, or nothing is written down yet.
        GitError: Git can't say which branch this is.
        OSError: A file can't be read or written.
    """
    refuse_main(app, main_branch)
    held = read_record(app)
    if not held:
        raise ChecksError(NO_RECORD)
    if PLANTED in held["visits"]:
        return ALREADY
    held["visits"].append(PLANTED)
    write_record(app, held)
    return (
        "Planted a check that has to fail. Push this branch, open a draft pull request "
        "that says it's never merged, and ask prove-checks once its checks are done."
    )


def prove_checks(
    client: Client, repo: str, title: str, planted: str, clean: str
) -> str:
    """Say that GitHub stopped the planted check and nothing else, or why not.

    Args:
        client: Asks GitHub.
        repo: The app's repo, like owner/name.
        title: What add_checks called the checks.
        planted: The commit with the check that has to fail.
        clean: The commit before it, with the same checks.

    Raises:
        ChecksError: The gate isn't proved. The message says what to do.
        HelperError: GitHub failed.
    """
    bad, good = (_read_gate(client, repo, title, commit) for commit in (planted, clean))
    if bad["state"] == PASSED:
        raise ChecksError(NOT_CAUGHT.format(planted[:7]))
    log = read_log(client, repo, bad["id"], LOG_LINES)["lines"]
    if not any(str(PLANTED["request"]) in line for line in log):
        raise ChecksError(OTHER_REASON.format(planted[:7]))
    if good["state"] != PASSED:
        raise ChecksError(NOT_CLEAN.format(clean[:7]))
    return PROVED.format(planted[:7], clean[:7])


def _read_gate(client: Client, repo: str, title: str, commit: str) -> dict[str, Any]:
    """Return what GitHub's own computers say of the goblin's checks on a commit."""
    found = [
        check
        for check in read_checks(client, repo, commit)["checks"]
        # Anyone's app can report a check by the same name.
        if check["by"] == GITHUBS_OWN and check["name"] == title
    ]
    if not found:
        raise ChecksError(NEVER_RAN.format(commit[:7]))
    newest: dict[str, Any] = max(found, key=lambda check: int(check["id"]))
    if newest["state"] not in {PASSED, FAILED}:
        raise ChecksError(STILL_RUNNING.format(commit[:7]))
    return newest


def _find_place(app: Path, checks: Checks) -> tuple[str, str, str]:
    """Return a file that's free or already right, its title and its text."""
    titles = {*_read_titles(app)}
    return next(
        place
        for number in count(1)
        if _fits(app, place := _name_place(checks, number), titles)
    )


def _name_place(checks: Checks, number: int) -> tuple[str, str, str]:
    """Return a file for the checks, with a number when it isn't the first."""
    file, title = (
        (FILE, NAME) if number == 1 else (f"{FILE}-{number}", f"{NAME} {number}")
    )
    return f"{WORKFLOWS}/{file}.yml", title, _render(checks, file, title)


def _fits(app: Path, place: tuple[str, str, str], titles: set[str]) -> bool:
    """Say whether a file can go there, or is there already just like this."""
    name, title, text = place
    path = app / name
    if path.is_symlink():
        # Writing to it would write wherever it leads.
        return False
    if path.exists():
        return path.read_bytes() == text.encode()
    # The reviewer waits for its checks by their title, so two can't share one.
    return title not in titles


def _read_titles(app: Path) -> Iterator[str]:
    """Return the name of each workflow that's there, and of everything in it."""
    for path in filter(Path.is_file, (app / WORKFLOWS).glob("*.y*ml")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for title in re.findall(r"^[ -]*name:\s*(.+?)\s*$", text, re.MULTILINE):
            yield title.strip("\"'")


def _render(checks: Checks, file: str, title: str) -> str:
    """Fill in the workflow."""
    values = {
        "__NAME__": title,
        "__FILE__": file,
        "__MAIN_BRANCH__": checks.main_branch,
        "__PYTHON__": checks.python,
        # Each of these stands for a whole line, or for none.
        '      - run: "__INSTALL__"\n': _write_steps(checks.install),
        '      - run: "__RUN__"\n': _write_steps(checks.run),
    }
    # One pass, so a value that looks like a blank is never filled in itself.
    blank = re.compile("|".join(map(re.escape, values)))
    text = fill_limits(TEMPLATE.read_text(encoding="utf-8"))
    return blank.sub(lambda found: values[found[0]], text)


def _write_steps(commands: Iterable[str]) -> str:
    """Write each command as a step. YAML reads JSON's text as it is."""
    return "".join(f"      - run: {json.dumps(command)}\n" for command in commands)
