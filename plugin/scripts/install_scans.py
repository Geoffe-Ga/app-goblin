"""Put the scheduled scans in an app's repo, once the person knows what it costs.

    install_scans.py PATH_TO_REPO            say what it costs, and write nothing
    install_scans.py PATH_TO_REPO --agreed   write the files, after their yes

Exit codes: 0 done, 1 nothing was written, and why, 2 wrong command.
"""

import argparse
import ast
import sys
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

from cost_note import COSTS, CostError, find_old, read_notes
from goblin.limits import fill_limits
from install_review import CannotInstallError, put

SCRIPTS = Path(__file__).resolve().parent
TEMPLATES = SCRIPTS.parent / "templates" / "scans"
WORKFLOW = ".github/workflows/claude-scan.yml"
HOME = ".github/scans"
TARGETS = {
    "scan.yml.tmpl": WORKFLOW,
    "bugs.md.tmpl": f"{HOME}/bugs.md",
    "rules.md.tmpl": f"{HOME}/rules.md",
    "security.md.tmpl": f"{HOME}/security.md",
}
SCRIPT = Path("scan_intake.py")
EACH_RUN = """\
Three scans run once a week, on GitHub: for security, for packages and for bugs. The \
first and the last use some of the Claude plan below each time. The one for packages \
doesn't use it. All three use some of the month's checks if the project is private.
"""
ASK = """
Nothing was written. Show the person this, and wait. After their yes, run it again \
with --agreed."""
NEXT = f"""\
Open a pull request with these files, and leave the merge to the person. Ask them to \
turn on Dependabot alerts in the repo's settings, under Advanced Security. The first \
scans come on the Monday after that. To stop them, delete {WORKFLOW} and {HOME}."""


def imported(script: Path) -> Iterator[Path]:
    """Name each of the goblin's own files that a script imports."""
    tree = ast.parse((SCRIPTS / script).read_bytes())
    for line in ast.walk(tree):
        if isinstance(line, ast.ImportFrom) and line.module:
            path = Path(*line.module.split("."))
            if (SCRIPTS / path.parts[0]).is_dir():
                yield path.with_suffix(".py")
                yield from (folder / "__init__.py" for folder in path.parents[:-1])


def parts() -> list[Path]:
    """List the script and everything it needs, for an app that has no plugin."""
    needed: dict[Path, None] = {}
    waiting = [SCRIPT]
    while waiting:
        script = waiting.pop()
        if script not in needed:
            needed[script] = None
            waiting.extend(imported(script))
    return sorted(needed)


def files() -> dict[str, bytes]:
    """Return each file's place in the app and what's in it."""
    return {
        target: fill_limits((TEMPLATES / template).read_text("utf-8")).encode()
        for template, target in TARGETS.items()
    } | {f"{HOME}/{part.as_posix()}": (SCRIPTS / part).read_bytes() for part in parts()}


def costs(page: Path, today: date) -> str:
    """Say what the scans use, in the words of the cost notes.

    Raises:
        CostError: A price can't be trusted.
    """
    notes = read_notes(page.read_text(encoding="utf-8"))
    used = [notes["claude"], notes["github-checks"]]
    if old := [problem for note in used for problem in find_old(note, today)]:
        raise CostError("\n".join(old))
    return "\n\n".join([EACH_RUN.strip(), *(note.text() for note in used)])


def main(
    argv: list[str] | None = None, page: Path = COSTS, today: date | None = None
) -> int:
    """Say what the scans cost, or install them and say what comes next."""
    parser = argparse.ArgumentParser(
        description="Put the scheduled scans in an app's repo."
    )
    parser.add_argument("repo", type=Path)
    parser.add_argument(
        "--agreed",
        action="store_true",
        help="the person saw the cost and said yes in chat",
    )
    parser.add_argument(
        "--replace", action="store_true", help="replace files that differ"
    )
    options = parser.parse_args(argv)
    try:
        if not options.agreed:
            print(costs(page, today or datetime.now(UTC).date()), ASK, sep="\n")
            return 0
        written = put(options.repo, files(), replace=options.replace)
    except (CannotInstallError, CostError, OSError) as error:
        print(f"Nothing was installed: {error}", file=sys.stderr)
        return 1
    if not written:
        print("The scans are already installed.")
        return 0
    print(*(f"Wrote {name}" for name in written), NEXT, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
