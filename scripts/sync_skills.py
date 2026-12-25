"""Copy the shared skills from one pinned commit of well-worn-tools.

plugin/skills.lock.json lists the skills, the commit they come from and a
SHA-256 for every file. Skills are changed at the source, never here. sgsg keeps
the same two things in its reference folder, and --into fills that one.

    python3 scripts/sync_skills.py                 # make the copies match the lock
    python3 scripts/sync_skills.py --commit SHA    # move every copy to a commit
    python3 scripts/sync_skills.py --add decide    # bundle one more skill
    python3 scripts/sync_skills.py --into ../start_green_stay_green/reference
"""

import argparse
import hashlib
import json
import os
import re
import subprocess  # nosec B404 - runs git with fixed arguments
import sys
import tempfile
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_FOLDER = ".claude/skills"
SKILL_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")
SKILL_FILE, SCRIPT_FILE, SUBMODULE = "100644", "100755", "160000"


class SyncError(Exception):
    """The copies can't be made. The message says why."""


@dataclass(frozen=True)
class Lock:
    """Where the skills come from, and a SHA-256 for each file of each skill.

    left_out names the other skills at the source. No bundled skill may send
    Claude to one of them.
    """

    source: str
    commit: str
    skills: dict[str, dict[str, str]]
    left_out: list[str]


@dataclass(frozen=True)
class SkillFile:
    """One file of a skill, as the source holds it."""

    content: bytes
    is_executable: bool


Skill = dict[str, SkillFile]


def check_names(names: Iterable[str]) -> None:
    """Refuse a name that could lead out of the skills folder."""
    for name in names:
        if not SKILL_NAME.fullmatch(name):
            raise SyncError(f"{name!r} isn't a skill name.")


def read_lock(path: Path) -> Lock:
    """Return the lock, or explain what's wrong with it."""
    try:
        lock = Lock(**json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError) as error:
        raise SyncError(f"Can't read {path.name}: {error}") from error
    if not (isinstance(lock.source, str) and isinstance(lock.commit, str)):
        raise SyncError(f"{path.name} needs a source and a commit.")
    if not (isinstance(lock.skills, dict) and isinstance(lock.left_out, list)):
        raise SyncError(f"{path.name} needs a list of skills with their files.")
    check_names(lock.skills)
    return lock


def run_git(repo: Path, *arguments: str) -> bytes:
    """Run git in a repo and return exactly what it printed.

    Git may fetch over https or from this computer, and in no other way.
    """
    try:
        result = subprocess.run(  # nosec B603 B607 - no shell, checked arguments
            ["git", f"--git-dir={repo}", *arguments],
            capture_output=True,
            check=True,
            env=os.environ | {"GIT_ALLOW_PROTOCOL": "https:file"},
        )
    except subprocess.CalledProcessError as error:
        reason = error.stderr.decode(errors="replace").strip()
        raise SyncError(f"git {arguments[0]} failed: {reason}") from error
    except OSError as error:
        raise SyncError(f"Can't run git: {error}") from error
    return result.stdout


def fetch_commit(repo: Path, source: str, commit: str) -> None:
    """Bring one commit, without its history, into an empty repo."""
    if not FULL_COMMIT.fullmatch(commit):
        raise SyncError(f"{commit!r} isn't a full commit of 40 characters.")
    run_git(repo, "init", "--quiet", "--bare")
    try:
        run_git(repo, "fetch", "--quiet", "--depth=1", "--", source, commit)
    except SyncError as error:
        raise SyncError(f"Can't get commit {commit} from {source}: {error}") from error


def read_skill(repo: Path, commit: str, name: str) -> Skill:
    """Return every file of one skill at a commit."""
    folder = f"{SOURCE_FOLDER}/{name}/"
    listing = run_git(repo, "ls-tree", "-r", "-z", commit, "--", folder)
    skill: Skill = {}
    for entry in listing.decode().split("\0")[:-1]:
        details, path = entry.split("\t", 1)
        mode, _, blob = details.split()
        inner = path.removeprefix(folder)
        if mode not in {SKILL_FILE, SCRIPT_FILE}:
            kind = "a submodule" if mode == SUBMODULE else "a link"
            raise SyncError(f"{name}/{inner} is {kind}. Only plain files are copied.")
        content = run_git(repo, "cat-file", "blob", blob)
        skill[inner] = SkillFile(content, mode == SCRIPT_FILE)
    if "SKILL.md" not in skill:
        raise SyncError(f"{name} isn't a skill at {commit}.")
    return skill


def list_skills(repo: Path, commit: str) -> set[str]:
    """Return the name of every skill at a commit."""
    listing = run_git(repo, "ls-tree", "--name-only", commit, "--", f"{SOURCE_FOLDER}/")
    return {path.rpartition("/")[2] for path in listing.decode().splitlines()}


def write_skill(folder: Path, skill: Skill) -> None:
    """Replace a skill's folder with these files and nothing else.

    The new folder is written in full beside the old one before they trade
    places, so a full disk can't leave half a skill.
    """
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".sync-") as beside:
        fresh = Path(beside) / "fresh"
        for inner, file in skill.items():
            path = fresh / inner
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(file.content)
            path.chmod(0o755 if file.is_executable else 0o644)
        old = Path(beside) / "old"
        if folder.exists():
            folder.rename(old)
        try:
            fresh.rename(folder)
        except OSError:
            if old.exists():
                old.rename(folder)
            raise


def write_lock(path: Path, lock: Lock) -> None:
    """Save the lock in an order that never changes by itself."""
    path.write_text(json.dumps(asdict(lock), indent=2) + "\n", encoding="utf-8")


def sync(folder: Path, commit: str | None, added: list[str], source: str | None) -> int:
    """Make a folder's copies match the source, and return how many there are.

    Everything is read and checked before the first file is written.
    """
    lock_path = folder / "skills.lock.json"
    lock = read_lock(lock_path)
    check_names(added)
    for name in added:
        if name not in lock.skills and (folder / "skills" / name).exists():
            raise SyncError(f"{name} is one of the folder's own skills.")
    commit = commit or lock.commit
    names = sorted({*lock.skills, *added})

    with tempfile.TemporaryDirectory() as fetched:
        repo = Path(fetched)
        fetch_commit(repo, source or lock.source, commit)
        skills = {name: read_skill(repo, commit, name) for name in names}
        left_out = sorted(list_skills(repo, commit) - {*names})

    for name, skill in skills.items():
        write_skill(folder / "skills" / name, skill)
    fingerprints = {
        name: {
            inner: hashlib.sha256(file.content).hexdigest()
            for inner, file in sorted(skill.items())
        }
        for name, skill in skills.items()
    }
    write_lock(lock_path, Lock(lock.source, commit, fingerprints, left_out))
    return len(skills)


def main(arguments: list[str] | None = None, root: Path = ROOT) -> int:
    """Copy the skills, or say what stopped it."""
    parser = argparse.ArgumentParser(description="Copy the shared skills.")
    parser.add_argument("--commit", help="move to this commit of the source")
    parser.add_argument("--add", nargs="+", default=[], help="skills to bundle too")
    parser.add_argument("--source", help="read a local clone in place of GitHub")
    parser.add_argument(
        "--into", type=Path, default=root / "plugin", help="fill this folder instead"
    )
    options = parser.parse_args(arguments)
    try:
        count = sync(options.into, options.commit, options.add, options.source)
    except (SyncError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"{count} skills match the source.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
