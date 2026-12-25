"""Find keys and passwords in what's about to be pushed.

A push sends every commit, so each one is read and not only the newest files.
A value that's found is never printed, only its kind and its place.
"""

import os
import re
import shutil
import subprocess  # nosec B404 - git is the only way to read what a push sends
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import groupby
from pathlib import Path, PurePosixPath

from goblin.safety.quote import show_hidden

NO_GIT = "git isn't installed"
GIT_FAILED = "git couldn't read this repo"
# The first git that can show what a person typed while settling a conflict.
OLDEST_GIT = (2, 36)
OLD_GIT = "This is git {}.{}, and the check needs {}.{} or newer"
PLAIN = ("--no-show-signature", "--no-notes")

# Kinds that can be told by their shape. Where two of them fit the same text, the
# one that's higher in this list is reported.
SHAPES = (
    ("a private key", r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----"),
    ("a GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_\w{60,})"),
    ("a Stripe key", r"\b(?:[sr]k_(?:live|test)_|whsec_)[A-Za-z0-9]{16,}"),
    ("an AI service's key", r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}"),
    ("an AWS key", r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    ("a Google key", r"\bAIza[A-Za-z0-9_-]{35}"),
    ("a Slack token", r"\bxox[abeoprs]-[A-Za-z0-9-]{20,}"),
    ("an npm token", r"\bnpm_[A-Za-z0-9]{36}"),
    ("a PyPI token", r"\bpypi-[A-Za-z0-9_-]{50,}"),
    ("a signed token", r"\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}"),
    (
        "a password in an address",
        r"\b[a-z][a-z0-9+]{1,20}://[^\s:/@]*:[^\s:/@]{6,}@"
        r"(?!localhost\b|127\.0\.0\.1\b)",
    ),
)
KNOWN = re.compile("|".join(f"({shape})" for _, shape in SHAPES))
# A name like API_KEY, then a value of letters and digits. The start of a long
# value is enough to judge it, and the limit keeps a huge line from taking ages.
NAMED = re.compile(
    r"(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)"
    r"[\w.-]{0,20}[\"']?\s{0,5}(?:=>|:=|=|:)\s{0,5}[\"']?([\w+/=-]{16,200})",
    re.IGNORECASE,
)
UNKNOWN_KIND = "what looks like a key or a password"
STAND_IN = re.compile(
    r"example|placeholder|change.?me|your|dummy|x{4}|\$\{", re.IGNORECASE
)
MIXED = re.compile(r"(?=[^\W_]*[A-Za-z])(?=[^\W_]*\d)[^\W_]{12,}")

KEY_FILES = re.compile(
    r"\.env(?:\.(?!example$|sample$|template$)[\w.-]+)?"
    r"|id_(?:rsa|dsa|ecdsa|ed25519)|.*\.(?:p12|pfx|jks|keystore)"
)
HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class GitError(Exception):
    """Git couldn't say what's about to be pushed."""


@dataclass(frozen=True)
class Found:
    """One secret in one line. The value never shows when this is printed."""

    kind: str
    value: str = field(repr=False)

    @property
    def title(self) -> str:
        """Return the kind, ready to start a sentence."""
        return self.kind[0].upper() + self.kind[1:]


@dataclass(frozen=True)
class Line:
    """One line that a commit adds or takes away."""

    commit: str
    path: str
    number: int
    added: bool
    text: str = field(repr=False)


@dataclass(frozen=True)
class Report:
    """The answer, and the words that explain it."""

    passed: bool
    text: str


@dataclass(frozen=True)
class Problem:
    """A secret in a commit, and where a person can find it."""

    # What a person can settle: a commit, a file and a line. It's written the
    # way git does, so 1a2b3c4^ is the state before that commit. When a line
    # holds more than one secret, the second one's place ends in #2.
    place: str
    sentence: str
    commit: str
    added: bool
    value: str = field(repr=False)


def looks_random(value: str) -> bool:
    """Say whether a value is more like a key than like words."""
    return bool(MIXED.search(value)) and not STAND_IN.search(value)


def find_secrets(text: str) -> Iterator[Found]:
    """Find each secret in one piece of text.

    The order matters: a place like 1a2b3c4:app.py:3#2 means the second one that's
    found here. Known shapes come first, and then values that only have a name.
    """
    known = [match for match in KNOWN.finditer(text) if not STAND_IN.search(match[0])]
    for match in known:
        yield Found(SHAPES[(match.lastindex or 1) - 1][0], match[0])
    for match in NAMED.finditer(text):
        value = match[1]
        if looks_random(value) and not any(value in seen[0] for seen in known):
            yield Found(UNKNOWN_KIND, value)


def each_secret(text: str) -> Iterator[tuple[Found, str, str]]:
    """Find each different secret once, with what sets its place apart.

    The first one needs nothing. After it come an ending for the place and words
    for the sentence, so that settling one never settles its neighbor.
    """
    different: dict[str, Found] = {}
    for found in find_secrets(text):
        different.setdefault(found.value, found)
    for number, found in enumerate(different.values(), start=1):
        if number == 1:
            yield found, "", ""
        else:
            yield found, f"#{number}", f", number {number}"


def hide(text: str) -> str:
    """Cover any secret in text that will be printed."""
    for found in find_secrets(text):
        text = text.replace(found.value, "(hidden)")
    return text


def run_git(repo: Path, *arguments: str, **settings: str) -> str:
    """Run git in a folder and return what it prints.

    The settings are environment variables that it gets on top of the usual ones.
    """
    program = shutil.which("git")
    if program is None:
        raise GitError(NO_GIT)
    try:
        raw = subprocess.run(  # nosec B603 - a fixed program, and no shell
            [program, *arguments],
            cwd=repo,
            env=os.environ | settings,
            capture_output=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise GitError(GIT_FAILED) from error
    return raw.decode("utf-8", errors="replace")


def git(repo: Path, *arguments: str) -> str:
    """Run git in a repo, and say so when it's too old for this check."""
    try:
        return run_git(repo, *arguments)
    except GitError as error:
        version = re.search(r"(\d+)\.(\d+)", run_git(repo, "version"))
        if version and (int(version[1]), int(version[2])) < OLDEST_GIT:
            message = OLD_GIT.format(version[1], version[2], *OLDEST_GIT)
            raise GitError(message) from error
        raise


def read_messages(repo: Path, unpushed: list[str]) -> dict[str, str]:
    """Return the message of each commit that's about to be pushed."""
    entries = git(repo, "log", "-z", *PLAIN, "--format=%H%n%B", *unpushed).split("\0")
    pairs = (entry.partition("\n") for entry in entries if entry)
    return {commit: message for commit, _, message in pairs}


def read_hunk(
    raw: Iterator[str], header: re.Match[str]
) -> Iterator[tuple[int, bool, str]]:
    """Return the number, the direction and the text of each changed line.

    The header says how many lines follow. Counting them keeps a file that
    holds a diff of its own from being read as part of this one.
    """
    old, old_count, new, new_count = (int(part or 1) for part in header.groups())
    old_end, new_end = old + old_count, new + new_count
    for line in raw:
        if line.startswith("-"):
            yield old, False, line[1:]
            old += 1
        elif line.startswith("+"):
            yield new, True, line[1:]
            new += 1
        if old >= old_end and new >= new_end:
            return


def read_name(line: str) -> str | None:
    """Return the path in a line like +++ b/app.py, or None for no file.

    Git puts a name with a quote mark or a line break in quotes, with a \\ before
    what would confuse a reader. The path stays that way, ready to print.
    """
    name = line[4:].removesuffix("\t")
    if name == "/dev/null":
        return None
    if name.startswith('"'):
        name = name[1:-1]
    return show_hidden(name[2:])


def read_lines(repo: Path, unpushed: list[str]) -> Iterator[Line]:
    """Return each line that the commits add or take away, oldest commit first."""
    # A person's git settings can't change this: no outside programs, no colors,
    # no other layout, and no file skipped for being called binary.
    raw = git(
        repo,
        *("-c", "core.quotePath=false"),
        *("log", *PLAIN, "--reverse", "--topo-order", "--format=commit %H"),
        *("--patch", "--unified=0", "--text", "--no-renames", "--no-color"),
        *("--no-ext-diff", "--no-textconv", "--diff-merges=remerge"),
        *("--inter-hunk-context=0", "--no-relative", "--submodule=short"),
        *("--src-prefix=a/", "--dst-prefix=b/"),
        *unpushed,
    )
    lines = iter(raw.split("\n"))
    commit = path = ""
    for line in lines:
        if line.startswith("commit "):
            commit = line[7:]
        elif line.startswith(("--- ", "+++ ")):
            path = read_name(line) or path
        elif header := HUNK.match(line):
            for number, added, text in read_hunk(lines, header):
                yield Line(commit, path, number, added, text)


def problems_in_lines(lines: list[Line]) -> Iterator[Problem]:
    """Name each key file and each secret in the lines of one commit."""
    seen = set()
    for line in lines:
        short = line.commit[:7]
        action = "added" if line.added else "removed"
        where = f"{action} in commit {short}."
        place = f"{short}{'' if line.added else '^'}:{line.path}"
        path = hide(line.path)
        if (line.path, line.added) not in seen:
            seen.add((line.path, line.added))
            if KEY_FILES.fullmatch(PurePosixPath(line.path).name):
                sentence = f"{path} is a kind of file that holds keys, {where}"
                yield Problem(place, sentence, line.commit, line.added, line.path)
        for found, ending, which in each_secret(line.text):
            on_line = f"{found.title}{which} on line {line.number} of {path}"
            yield Problem(
                place=f"{place}:{line.number}{ending}",
                sentence=f"{on_line}, {where}",
                commit=line.commit,
                added=line.added,
                value=found.value,
            )


def problems_in_messages(messages: dict[str, str]) -> Iterator[Problem]:
    """Name each secret in the words of a commit."""
    for commit, message in messages.items():
        short = commit[:7]
        for found, ending, which in each_secret(message):
            sentence = f"{found.title}{which} in the message of commit {short}."
            place = f"{short}{ending}"
            yield Problem(place, sentence, commit, added=True, value=found.value)


def find_leaked(problems: list[Problem]) -> set[str]:
    """Return the values that were on the remote before this push.

    A commit can only take away what was there. When no earlier commit in this
    push added it, the remote has it already.
    """
    leaked: set[str] = set()
    added: set[str] = set()
    for _, group in groupby(problems, key=lambda problem: problem.commit):
        changes = list(group)
        leaked |= {p.value for p in changes if not p.added} - added
        added |= {p.value for p in changes if p.added}
    return leaked


def explain(problems: list[Problem], leaked: set[str], remote: str) -> str:
    """Write the answer that says no, with the most urgent step first."""
    listed = []
    for problem in problems:
        already = f" It's already on {remote}." if problem.value in leaked else ""
        listed.append(f"- {problem.sentence}{already}")
    steps = []
    if any(problem.value in leaked for problem in problems):
        steps.append(
            "Replace it first: make a new one where it came from, and turn the old "
            "one off. Until then it works for anyone who saw it. Tidying up the code "
            "and its history comes second."
        )
    if any(problem.value not in leaked for problem in problems):
        steps.append(
            "Take it out of the commit and not only out of the file, because a push "
            "sends every commit. Keep it in the app's secret settings. If anyone "
            "else could have seen it, replace it as well."
        )
    return "\n".join(["Stop. Don't push yet.", *listed, *steps])


def scan(
    repo: Path,
    remote: str = "origin",
    settled: frozenset[str] = frozenset(),
    newest: str = "HEAD",
) -> Report:
    """Look for secrets in the commits up to one that the remote doesn't have.

    Args:
        repo: A folder in the repo.
        remote: The remote that the push goes to.
        settled: Places the person looked at, like "1a2b3c4:app.py:3", that
            hold no secret or one that's been replaced.
        newest: The last commit that goes out.

    Raises:
        GitError: Git couldn't answer, so nothing was checked.
    """
    unpushed = [newest, "--not", f"--remotes={remote}"]
    messages = read_messages(repo, unpushed)
    if not messages:
        return Report(True, f"Nothing to push: {remote} has every commit.")
    problems = [
        problem
        for _, lines in groupby(read_lines(repo, unpushed), lambda line: line.commit)
        for problem in problems_in_lines(list(lines))
    ]
    leaked = find_leaked(problems)
    problems.extend(problems_in_messages(messages))
    left = [problem for problem in problems if problem.place not in settled]
    if left:
        return Report(False, explain(left, leaked, remote))
    count = len(messages)
    commits = "1 commit that isn't" if count == 1 else f"{count} commits that aren't"
    return Report(True, f"No known kind of secret in the {commits} on {remote} yet.")
