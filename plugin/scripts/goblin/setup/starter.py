"""Put the starter app into an empty repo, once the person has said yes to it.

The starter comes from Start Green Stay Green, which makes an app whose checks pass
on the first push. It's made in a folder of its own, and only what's missing is
copied, so nothing in the repo is ever replaced.
"""

import os
import re
import subprocess  # nosec B404 - the generator is a program of its own
import sys
import tempfile
import venv
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from goblin.approvals.source import ApprovalError
from goblin.approvals.store import check
from goblin.setup.choices import PAGE, Choices, SetupError, read_page
from goblin.spec.data import SpecError
from goblin.spec.status import check_ready
from goblin.state.look import PLANNING_FOLDER

# The generator's release and its packages, so everybody gets what was tested here.
PACKAGES = Path(__file__).with_name("generator.txt")
# Refuse a file without a known fingerprint, and one that first has to be built.
ONLY_KNOWN = ("--require-hashes", "--only-binary", ":all:")
# App Goblin brings its own reviewer. This one takes its rules from the very pull
# request that it judges, and two reviews would use up the plan twice as fast.
LEFT_OUT = frozenset({".github/workflows/code-review.yml"})
# What GitHub's own page for a new repo can put in it. Theirs stays.
FROM_GITHUB = frozenset({".gitignore", ".gitattributes", "LICENSE", "README.md"})
# This one says when it was made, so it's never the same twice.
WITH_ITS_TIME = frozenset({".secrets.baseline"})
# Git's settings can hold a sign-in, and half of them would stop git altogether.
KEY_LIKE = re.compile(
    r"token|key|secret|password|credential|^git_config", re.IGNORECASE
)
# Where programs look for settings and sign-ins that belong to a person.
HOMES = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")
MINUTES = 60
INSTALL_MINUTES, MAKE_MINUTES = 5, 2

NOT_EMPTY = (
    "This repo already holds {}. The starter is only for a new app, so nothing was "
    "written. If they built that app somewhere else, use the rescue-audit skill."
)
NO_TOOLS = (
    "Python couldn't make a folder of its own for the generator, so nothing was "
    "written. On Debian and Ubuntu, that takes the python3-venv package."
)
NOTHING_MADE = "The generator didn't end with exactly one app, so nothing was written."
ALTERED = (
    "A package that was downloaded isn't the one that was tested here, so it was "
    "refused and nothing was written. Try again later, and don't install it by hand."
)
# What pip says when a fingerprint is wrong.
WRONG_FINGERPRINT = "DO NOT MATCH THE HASHES"
FAILED = "Couldn't {}, so nothing was written. It said: {}"

Run = Callable[[list[str], int, Path | None], None]


@dataclass(frozen=True)
class Yeses:
    """The messages where the person said yes, which the caller read in chat."""

    scope: str | None
    setup: str | None


@dataclass(frozen=True)
class Written:
    """What a starter put into the repo, and what it left as it was."""

    new: list[str]
    kept: list[str]


def add_starter(app: Path, clone: Path, yeses: Yeses, make: "Maker") -> Written:
    """Copy the starter into a clone of the app's repo.

    Args:
        app: The folder with the app's planning files.
        clone: A clone of the repo, with its main branch checked out.
        yeses: The messages that said yes to the scope and to the setup.
        make: Makes the starter for these choices and returns its files.

    Raises:
        SetupError: A yes is missing, the generator failed, or the repo already
            holds an app. Nothing was written.
        OSError: A file can't be read or written.
    """
    choices = _agreed(app, yeses)
    if not (clone / ".git").exists():
        raise SetupError(f"{clone} isn't a clone of a repo.")
    files = {name: held for name, held in make(choices).items() if name not in LEFT_OUT}
    there = _files_in(clone)
    same = {name for name in there & {*files} if _holds(clone / name, files[name])}
    kept = there & FROM_GITHUB - same
    planning = {name for name in there if name.startswith(f"{PLANNING_FOLDER}/")}
    if others := sorted(there - same - kept - planning - WITH_ITS_TIME):
        raise SetupError(NOT_EMPTY.format(_list(others)))
    new = sorted({*files} - there)
    for name in new:
        _write(clone / name, files[name])
    return Written(new, sorted(kept))


def _agreed(app: Path, yeses: Yeses) -> Choices:
    """Return the choices, if the person said yes to the scope and to this page."""
    try:
        check_ready(app, yeses.scope)
        choices = read_page(app)
        check(app, "setup", yeses.setup, [PAGE])
    except (SpecError, ApprovalError) as error:
        raise SetupError(str(error)) from error
    return choices


def _files_in(clone: Path) -> set[str]:
    """Name every file and link in a clone, except git's own."""
    return {
        path.relative_to(clone).as_posix()
        for path in clone.rglob("*")
        if (path.is_symlink() or not path.is_dir())
        and path.relative_to(clone).parts[0] != ".git"
    }


def _holds(path: Path, held: bytes) -> bool:
    """Say whether a file is this one already, byte for byte."""
    return not path.is_symlink() and path.read_bytes() == held


def _write(path: Path, held: bytes) -> None:
    """Write a file that isn't there yet, and let a script run."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as new:
        new.write(held)
    if held.startswith(b"#!"):
        path.chmod(0o755)


def _list(names: list[str], most: int = 3) -> str:
    """Name a few files, and say how many more there are."""
    more = len(names) - most
    listed = ", ".join(names[:most])
    return f"{listed} and {more} more" if more > 0 else listed


Maker = Callable[[Choices], dict[str, bytes]]


def run(command: list[str], minutes: int, home: Path | None = None) -> None:
    """Run a command without the keys in this session's variables.

    That keeps a key from ending up in a log or in the starter by accident. It's no
    wall: the command still runs as this person, and could open any file they can.
    So only the generator and the packages that were tested with it run here.

    Args:
        command: The program and its options.
        minutes: How long it may take.
        home: An empty folder to use as the person's own, so that settings and
            sign-ins aren't found where programs look for them.

    Raises:
        SetupError: It failed, or pip refused an altered package. Otherwise the
            message ends with its last words.
    """
    environment = without_keys(os.environ)
    if home:
        environment = {
            name: value
            for name, value in environment.items()
            if not name.startswith("XDG_")
        } | dict.fromkeys(HOMES, str(home))
    try:
        done = subprocess.run(  # nosec B603 - commands built here, and no shell
            command,
            env=environment,
            capture_output=True,
            text=True,
            timeout=minutes * MINUTES,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        problem = f"nothing for {minutes} minutes"
        raise SetupError(FAILED.format("make the starter", problem)) from error
    if done.returncode:
        if WRONG_FINGERPRINT in done.stderr:
            raise SetupError(ALTERED)
        said = (done.stderr.strip() or done.stdout.strip()).splitlines()[-1:]
        raise SetupError(
            FAILED.format("make the starter", *(said or ["no reason given"]))
        )


def without_keys(environment: Mapping[str, str]) -> dict[str, str]:
    """Leave out every variable that could hold a key."""
    return {
        name: value for name, value in environment.items() if not KEY_LIKE.search(name)
    }


def make_starter(choices: Choices, run_command: Run = run) -> dict[str, bytes]:
    """Install the generator for this one time, and return the files it makes.

    It and its packages come from a list with one exact version and the
    fingerprints of each, and an altered file is refused. They're ready-made files,
    so installing them runs no code of theirs.

    Raises:
        SetupError: It couldn't be installed, or it failed.
    """
    with tempfile.TemporaryDirectory() as folder:
        tools, made, home = (Path(folder, name) for name in ("tools", "made", "home"))
        made.mkdir()
        home.mkdir()
        try:
            venv.create(tools, with_pip=True)
        except subprocess.CalledProcessError as error:
            raise SetupError(NO_TOOLS) from error
        programs = tools / ("Scripts" if sys.platform == "win32" else "bin")
        pip = [str(programs / "python"), "-m", "pip", "--quiet", "install"]
        # No empty home here. The person's own settings may say how to reach the
        # package index, and a file they lead to still needs a known fingerprint.
        run_command([*pip, *ONLY_KNOWN, "-r", str(PACKAGES)], INSTALL_MINUTES, None)
        green = [str(programs / "green"), *init_options(choices, made)]
        run_command(green, MAKE_MINUTES, home)
        apps = [path for path in made.iterdir() if path.is_dir()]
        if len(apps) != 1:
            raise SetupError(NOTHING_MADE)
        [app] = apps
        return {
            path.relative_to(app).as_posix(): path.read_bytes()
            for path in sorted(app.rglob("*"))
            if path.is_file()
        }


def init_options(choices: Choices, into: Path) -> list[str]:
    """Return what to tell the generator."""
    # It takes no dots in a name, and a repo's name can have some.
    options = ["init", "--project-name", choices.name.replace(".", "-")]
    for language, folder in choices.parts:
        options += ["--language", f"{language}:{folder}" if folder else language]
    options += ["--license", choices.license]
    if choices.holder:
        options += ["--copyright-holder", choices.holder]
    return [*options, "--output-dir", str(into), "--offline", "--no-interactive"]
