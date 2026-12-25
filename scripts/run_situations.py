"""Replay recorded situations against the plugin's skills.

    python3 scripts/run_situations.py            every skill
    python3 scripts/run_situations.py version    only the skills you name
    python3 scripts/run_situations.py --since COMMIT    only what changed since then

A situation is one JSON file, tests/situations/SKILL/NAME.json. It holds what the
person said, the folder the skill worked in, the commands it ran with what they
printed, and the sentences of the skill that settled the rest. A replay runs the
commands again in a fresh copy of that folder, and checks that the skill still
says to run them and still holds those sentences.

It's free and gives the same answer every time, because no AI model takes part.
So it can't tell whether Claude would follow the skill.
"""

import argparse
import json
import os
import re
import shlex
import subprocess  # nosec B404
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = "${CLAUDE_PLUGIN_ROOT}"
SKILL_DIR = "${CLAUDE_SKILL_DIR}"
SITUATIONS = Path("tests/situations")
TIME_LIMIT = 30.0


class RecordingError(Exception):
    """A file that isn't a situation the runner can replay."""


class FieldError(RecordingError):
    """A name in the file that holds the wrong thing."""

    def __init__(self, name: str, wanted: str) -> None:
        super().__init__(f'"{name}" must be {wanted}.')


class Run(NamedTuple):
    """One command that the skill ran, and how it went."""

    words: list[str]
    exit: int
    prints: list[str]


class Situation(NamedTuple):
    """What happened once, written down so it can be checked again."""

    said: str
    files: dict[str, str]
    runs: list[Run]
    leaves: dict[str, str | list[str]]
    rules: list[str]


def refuse_unknown(record: dict[str, Any], known: tuple[str, ...]) -> None:
    """Stop at a misspelled name, which would otherwise be a check left out."""
    unknown = sorted({*record} - {*known})
    if unknown:
        raise RecordingError(f'The runner doesn\'t know "{unknown[0]}".')


def read_sentences(record: dict[str, Any], name: str) -> list[str]:
    """Return a list of texts, none of them empty."""
    value = record.get(name, [])
    if not isinstance(value, list) or not all(
        isinstance(text, str) and text.strip() for text in value
    ):
        raise FieldError(name, "a list of texts")
    return value


def read_paths(record: dict[str, Any], name: str) -> dict[str, Any]:
    """Return what was recorded for each path, all of them inside the folder."""
    value = record.get(name, {})
    if not isinstance(value, dict):
        raise FieldError(name, "a text for each path")
    for path in value:
        if PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts:
            raise RecordingError(f"{path} is outside the folder.")
    return value


def read_files(record: dict[str, Any], name: str) -> dict[str, str]:
    """Return the whole text of each file."""
    value = read_paths(record, name)
    if not all(isinstance(text, str) for text in value.values()):
        raise FieldError(name, "a text for each path")
    return value


def read_leaves(record: dict[str, Any]) -> dict[str, str | list[str]]:
    """Return what each file holds afterwards: all of it, or a list of its parts."""
    value = read_paths(record, "leaves")
    parts = {
        path: read_sentences(value, path)
        for path in value
        if isinstance(value[path], list)
    }
    if [] in parts.values():
        raise FieldError("leaves", "a text, or some parts of it, for each path")
    whole = {path: text for path, text in value.items() if path not in parts}
    return read_files({"leaves": whole}, "leaves") | parts


def read_command(command: object) -> list[str]:
    """Split a command into words. Only the plugin's own scripts can be replayed."""
    try:
        words = shlex.split(command) if isinstance(command, str) else []
    except ValueError:
        words = []
    script = words[2:3] if words[1:2] == ["-I"] else words[1:2]
    if words[:1] != ["python3"] or not "".join(script).startswith(
        (f"{PLUGIN_ROOT}/", f"{SKILL_DIR}/")
    ):
        raise RecordingError(
            f"Only python3 and a script in {PLUGIN_ROOT} or {SKILL_DIR} can be "
            f"replayed, not {command}."
        )
    return words


def read_run(record: object) -> Run:
    """Return one recorded command."""
    if not isinstance(record, dict):
        raise FieldError("runs", "a list of objects")
    refuse_unknown(record, ("command", "exit", "prints"))
    code = record.get("exit")
    if not isinstance(code, int) or isinstance(code, bool):
        raise FieldError("exit", "a number")
    return Run(
        read_command(record.get("command")), code, read_sentences(record, "prints")
    )


def read_situation(path: Path) -> Situation:
    """Return what a file recorded.

    Raises:
        OSError: The file can't be opened.
        RecordingError: It isn't a situation that checks something.
    """
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, RecursionError) as error:
        raise RecordingError(f"{path.name} isn't JSON.") from error
    if not isinstance(record, dict):
        raise RecordingError(f"{path.name} must hold an object.")
    refuse_unknown(record, Situation._fields)
    said = record.get("said")
    if not isinstance(said, str) or not said.strip():
        raise FieldError("said", "what the person said")
    runs = record.get("runs", [])
    if not isinstance(runs, list):
        raise FieldError("runs", "a list of objects")
    situation = Situation(
        said,
        read_files(record, "files"),
        [read_run(run) for run in runs],
        read_leaves(record),
        read_sentences(record, "rules"),
    )
    if not (situation.runs or situation.rules):
        raise RecordingError(f"{path.name} checks nothing.")
    return situation


def find_unsaid(skill: Path, situation: Situation) -> Iterator[str]:
    """Name every script, option and sentence that the skill no longer holds."""
    pages = " ".join(
        " ".join(page.read_text(encoding="utf-8").split())
        for page in sorted(skill.rglob("*.md"))
    )
    needed = [" ".join(rule.split()) for rule in situation.rules]
    for run in situation.runs:
        for word in run.words:
            if word.startswith((PLUGIN_ROOT, SKILL_DIR)):
                needed.append(word)
            elif word.startswith("--"):
                needed.append(word.split("=")[0])
    for words in dict.fromkeys(needed):
        if not re.search(rf"(?<![\w-]){re.escape(words)}(?![\w-])", pages):
            yield f'The skill no longer says "{words}".'


def run_again(run: Run, plugin: Path, skill: Path, folder: Path) -> Iterator[str]:
    """Run one command in the folder and name every difference."""
    words = [
        word.replace(PLUGIN_ROOT, str(plugin)).replace(SKILL_DIR, str(skill))
        for word in run.words[1:]
    ]
    told = " ".join(run.words)
    try:
        # No shell and no key. -B leaves no caches in the plugin.
        result = subprocess.run(  # nosec B603
            [sys.executable, "-B", *words],
            cwd=folder,
            env={"HOME": str(folder), "PATH": os.environ.get("PATH", "")},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
            timeout=TIME_LIMIT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        yield f"{told} didn't finish in {TIME_LIMIT:g} seconds."
        return
    problems = [
        f'{told} didn\'t print "{text}".'
        for text in run.prints
        if text not in result.stdout
    ]
    if result.returncode != run.exit:
        problems.append(f"{told} ended with {result.returncode}, not {run.exit}.")
    if problems:
        problems.append(f"It printed: {result.stdout.strip() or 'nothing'}")
    yield from problems


def write_files(folder: Path, files: dict[str, str]) -> None:
    """Write the folder as it was, line endings included."""
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))


def find_changes(folder: Path, situation: Situation) -> Iterator[str]:
    """Name every file that isn't what the recording says."""
    found = {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }
    for name in sorted({*found, *situation.files, *situation.leaves}):
        recorded = situation.leaves.get(name, situation.files.get(name))
        if name in found and isinstance(recorded, list):
            for part in recorded:
                if part.encode() not in found[name]:
                    yield f'{name} doesn\'t hold "{part}".'
        elif not isinstance(recorded, str) or found.get(name) != recorded.encode():
            yield f"{name} isn't as recorded."


def replay(situation: Situation, plugin: Path, skill: Path) -> Iterator[str]:
    """Name every way in which the skill no longer does what was recorded."""
    if not (skill / "SKILL.md").is_file():
        yield f"The plugin has no {skill.name} skill."
        return
    yield from find_unsaid(skill, situation)
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        write_files(folder, situation.files)
        for run in situation.runs:
            yield from run_again(run, plugin, skill, folder)
        yield from find_changes(folder, situation)


def check(path: Path, plugin: Path) -> bool:
    """Replay one file, print how it went, and return whether it passed."""
    skill = plugin / "skills" / path.parent.name
    title = f"{skill.name}/{path.stem}"
    try:
        situation = read_situation(path)
    except (OSError, RecordingError) as error:
        print(f"{title}: FAILED\n  {error}", file=sys.stderr)
        return False
    problems = list(replay(situation, plugin, skill))
    if problems:
        print(f'{title}: FAILED, for "{situation.said}"', file=sys.stderr)
        print(*(f"  {problem}" for problem in problems), sep="\n", file=sys.stderr)
        return False
    print(f"{title}: passed")
    return True


def find_changed(root: Path, since: str) -> set[str]:
    """Return the skills that may act differently since a commit.

    A file outside the skills, like a script, can be used by any of them.

    Raises:
        RecordingError: Git doesn't know the commit.
    """
    command = ["git", "-C", str(root), "diff", "--name-only", "-z", "--no-renames"]
    result = subprocess.run(  # nosec B603
        [*command, "--end-of-options", since, "--", "plugin"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise RecordingError(f"Git can't compare with {since}.")
    here = {path.parent.name for path in (root / "plugin/skills").glob("*/SKILL.md")}
    changed = set()
    for name in filter(None, result.stdout.split("\0")):
        parts = PurePosixPath(name).parts
        changed |= {parts[2]} if parts[1] == "skills" and len(parts) > 3 else here
    return changed & here


def replay_named(root: Path, names: set[str]) -> int:
    """Replay the situations of these skills, or all of them when none is named."""
    paths = sorted((root / SITUATIONS).rglob("*.json"))
    if names:
        paths = [path for path in paths if path.parent.name in names]
    missing = sorted(names - {path.parent.name for path in paths})
    if missing or not paths:
        print(f"No situations for {', '.join(missing) or 'any skill'}", file=sys.stderr)
        return 1
    results = [check(path, root / "plugin") for path in paths]
    print(f"{sum(results)} of {len(results)} situations passed.")
    return 0 if all(results) else 1


def replay_changed(root: Path, since: str) -> int:
    """Replay what changed. A skill with no situations is named, and doesn't fail."""
    try:
        changed = find_changed(root, since)
    except RecordingError as error:
        print(error, file=sys.stderr)
        return 1
    recorded = {path.parent.name for path in (root / SITUATIONS).rglob("*.json")}
    if unchecked := sorted(changed - recorded):
        print(f"Changed, with no situations: {', '.join(unchecked)}")
    if checked := changed & recorded:
        return replay_named(root, checked)
    print("No skill with a situation changed.")
    return 0


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """Replay the situations. Finding none to replay is a failure too."""
    parser = argparse.ArgumentParser(
        description="Replay recorded situations against the plugin's skills."
    )
    parser.add_argument("skills", nargs="*", help="only these skills (default: all)")
    parser.add_argument("--since", help="only the skills that changed since a commit")
    options = parser.parse_args(argv)
    if options.since is None:
        return replay_named(root, set(options.skills))
    if options.skills:
        parser.error("name the skills or a commit, not both")
    return replay_changed(root, options.since)


if __name__ == "__main__":
    sys.exit(main())
