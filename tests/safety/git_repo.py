"""A git repo made for one test, and a key to leak in it."""

import os
import subprocess  # nosec B404 - runs git in a folder made for the test
from pathlib import Path
from string import ascii_letters

# Every key here is made up, and put together from pieces so that no scanner
# takes this file for a leak.
LETTERS = "".join(f"{letter}{n % 10}" for n, letter in enumerate(ascii_letters))[:40]
STRIPE = "sk_" + "test_" + LETTERS[:24]


class Repo:
    """A git repo made for one test."""

    def __init__(self, root: Path) -> None:
        """Start an empty repo with fixed settings."""
        self.root = root
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *arguments: str) -> str:
        """Run git with no settings from this computer."""
        fixed = {
            "PATH": os.environ["PATH"],
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        for who in ("AUTHOR", "COMMITTER"):
            fixed |= {
                f"GIT_{who}_NAME": "Goblin",
                f"GIT_{who}_EMAIL": "goblin@example.com",
                f"GIT_{who}_DATE": "2026-01-01T00:00:00Z",
            }
        result = subprocess.run(  # nosec B603 B607 - fixed command, test-only input
            ["git", *arguments],
            cwd=self.root,
            env=fixed,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()

    def commit(self, message: str = "Change", **files: str | None) -> str:
        """Commit files, each named by its key, with _ in place of a dot."""
        for key, text in files.items():
            path = self.root / key.replace("_", ".")
            if text is None:
                path.unlink()
            else:
                path.write_text(text, encoding="utf-8")
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", f"--message={message}")
        return self.git("rev-parse", "--short=7", "HEAD")

    def pushed(self) -> None:
        """Record that everything so far is on the remote."""
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
