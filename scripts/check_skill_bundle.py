"""Check that the plugin's skills match their source and that nothing is missing.

    python3 scripts/check_skill_bundle.py

It needs no network: plugin/skills.lock.json holds a fingerprint for every
copied file, and the names of the skills at the source that aren't bundled.
"""

import hashlib
import re
import sys
from collections.abc import Iterator
from pathlib import Path

from sync_skills import ROOT, Lock, SyncError, read_lock

# Bundled skills already name these. The issue that brings each one in also
# takes it off this list, or the check fails.
ON_THE_WAY: dict[str, int] = {}
SKILL_CALL = re.compile(r"`/?([a-z0-9]+(?:-[a-z0-9]+)*)` skill\b")
# Code in a sentence, like `make[kind](page)`. It can look like a link.
CODE = re.compile(r"`[^`\n]+`")
LINK = re.compile(r"\]\(([^)#:\s]+)(?:#[^)]*)?\)")
OWN_FILE = re.compile(r"(?<![\w./}-])((?:scripts|references|assets)/[\w./-]*\w)")
# Claude fills these in when it loads a SKILL.md. A page that it opens later is a
# plain file, and in the shell they're empty.
FILLED_IN = re.compile(r"\$\{CLAUDE_\w+\}")
# So a page writes this in their place, and says first what it stands for.
STAND_IN = "PLUGIN_FOLDER"
WHAT_IT_IS = (
    f"**In the commands on this page,** `{STAND_IN}` stands for App Goblin's own "
    "folder: the one above this page that holds `scripts` and `skills`. Put its full "
    "path there."
)
PLUGIN_FILE = re.compile(rf"(?:\$\{{CLAUDE_PLUGIN_ROOT\}}|\b{STAND_IN})/([\w./-]*\w)")
SKILL_FOLDER_FILE = re.compile(r"\$\{CLAUDE_SKILL_DIR\}/([\w./-]*\w)")
REPO_FILE = re.compile(
    r"\.claude/skills/[\w-]+/(?:scripts|references|assets)/[\w./-]*\w"
)
# Duet refuses these. Only `gh api` with plain REST paths gets through.
REFUSED_COMMAND = re.compile(
    r"\bgh +(?:auth|cache|gist|issue|label|pr|project|release|repo|ruleset|run"
    r"|search|secret|variable|workflow)\b"
    r"|\bgh +api +graphql\b|\bapi\.github\.com/graphql\b"
)


def files_in(folder: Path) -> dict[str, Path]:
    """Return a skill's files by their path inside it, without Python's caches."""
    return {
        path.relative_to(folder).as_posix(): path
        for path in sorted(folder.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


def find_differences(plugin: Path, lock: Lock) -> Iterator[str]:
    """Name every copied file that isn't what the lock says."""
    for name, fingerprints in lock.skills.items():
        files = files_in(plugin / "skills" / name)
        for inner in sorted({*files, *fingerprints}):
            where = f"plugin/skills/{name}/{inner}"
            if inner not in files:
                yield f"{where} is missing."
            elif inner not in fingerprints:
                yield f"{where} isn't in the lock."
            elif (
                hashlib.sha256(files[inner].read_bytes()).hexdigest()
                != fingerprints[inner]
            ):
                yield f"{where} differs from its source."
    for name in sorted(lock.left_out):
        if (plugin / "skills" / name).exists():
            yield (
                f"plugin/skills/{name} has the name of a skill at the source, and no "
                "fingerprints. If it's a copy, remove the folder and run "
                f"scripts/sync_skills.py --add {name}. If it's our own, rename it."
            )


def names_skill(text: str, name: str) -> bool:
    """Tell whether a text sends Claude to this skill.

    A name with a hyphen always does. A plain word like "graph" does only when
    it's written as a skill.
    """
    word = rf"(?<![\w-]){re.escape(name)}(?![\w-])"
    if "-" in name:
        return re.search(word, text) is not None
    as_a_skill = rf"`/?{name}`|(?<![\w/])/{name}\b|\(use {word}|{word}`? skill\b"
    return re.search(as_a_skill, text) is not None


def find_absent_skills(plugin: Path, lock: Lock) -> Iterator[str]:
    """Name every skill that a bundled one sends Claude to and that isn't here."""
    here = {path.parent.name for path in (plugin / "skills").glob("*/SKILL.md")}
    for page in sorted((plugin / "skills").rglob("*.md")):
        text = page.read_text(encoding="utf-8")
        named = {name for name in lock.left_out if names_skill(text, name)}
        for name in sorted({*named, *SKILL_CALL.findall(text)} - here - {*ON_THE_WAY}):
            where = page.relative_to(plugin.parent).as_posix()
            yield f"{where} names the {name} skill, which isn't bundled."
    for name in sorted(here & {*ON_THE_WAY}):
        yield f"{name} is bundled now. Take it off ON_THE_WAY."


def find_targets(page: Path, skill: Path, plugin: Path) -> set[Path]:
    """Return every file that a page points to, whether it's there or not."""
    text = page.read_text(encoding="utf-8")
    return {
        *(page.parent / path for path in LINK.findall(CODE.sub("", text))),
        *(skill / path for path in OWN_FILE.findall(text)),
        *(plugin / path for path in PLUGIN_FILE.findall(text)),
        *(skill / path for path in SKILL_FOLDER_FILE.findall(text)),
    }


def find_absent_files(plugin: Path) -> Iterator[str]:
    """Name every file that a page points to and that isn't shipped."""
    for folder in (plugin / "references", *sorted((plugin / "skills").iterdir())):
        # The pages that several skills share go by the plugin's own folder.
        skill = plugin if folder.parent == plugin else folder
        for page in sorted(folder.rglob("*.md")):
            text = page.read_text(encoding="utf-8")
            where = page.relative_to(plugin.parent).as_posix()
            for target in sorted(find_targets(page, skill, plugin)):
                if not target.exists():
                    yield f"{where} points to {target.name}, which isn't shipped."
            for path in sorted({*REPO_FILE.findall(text)}):
                yield f"{where} points to {path}. An installed plugin isn't there."


def find_unfilled_folders(plugin: Path) -> Iterator[str]:
    """Name every page whose commands would look for a script in the wrong place."""
    for page in sorted(plugin.rglob("*.md")):
        text = page.read_text(encoding="utf-8")
        where = page.relative_to(plugin.parent).as_posix()
        if page.name != "SKILL.md":
            for name in sorted({*FILLED_IN.findall(text)}):
                yield (
                    f"{where} has {name}, which is filled in only in a SKILL.md. Write "
                    f"{STAND_IN}, and say first what it stands for."
                )
        if STAND_IN in text.partition(WHAT_IT_IS)[0]:
            yield f"{where} uses {STAND_IN} before this line: {WHAT_IT_IS}"


def find_refused_commands(plugin: Path) -> Iterator[str]:
    """Name every line that would send Claude to a command Duet refuses."""
    for skill in sorted((plugin / "skills").iterdir()):
        for path in files_in(skill).values():
            where = path.relative_to(plugin.parent).as_posix()
            text = path.read_text(encoding="utf-8", errors="replace")
            for place, line in enumerate(text.splitlines(), 1):
                for command in REFUSED_COMMAND.findall(line):
                    yield f"{where}:{place} has `{command}`, which Duet refuses."


def main(root: Path = ROOT) -> int:
    """Print every problem, and fail if there's one."""
    plugin = root / "plugin"
    try:
        lock = read_lock(plugin / "skills.lock.json")
    except SyncError as error:
        print(error, file=sys.stderr)
        return 1
    problems = [
        *find_differences(plugin, lock),
        *find_absent_skills(plugin, lock),
        *find_absent_files(plugin),
        *find_unfilled_folders(plugin),
        *find_refused_commands(plugin),
    ]
    if problems:
        print(*problems, sep="\n", file=sys.stderr)
        print(
            "Change a skill at its source, then run scripts/sync_skills.py.",
            file=sys.stderr,
        )
        return 1
    print(f"Every copied skill matches its source ({len(lock.skills)}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
