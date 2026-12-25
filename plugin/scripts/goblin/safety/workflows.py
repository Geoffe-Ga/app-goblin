"""Check that a repo's workflows keep the owner's keys away from strangers.

Anyone can open a pull request, so its code, its title and its branch name are
a stranger's. GitHub gives a workflow no keys when it runs on pull_request from
a fork. Some other starts do bring the keys along, and those are checked here.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from goblin.safety.quote import show_hidden
from goblin.safety.workflow_reader import (
    FOLD,
    Mapping,
    Node,
    Scalar,
    Sequence,
    UnreadableError,
    read_workflow,
)

FOLDER = Path(".github") / "workflows"

# A stranger can set these off, and they run with the owner's keys.
STARTS_WITH_KEYS = frozenset(
    {
        "discussion",
        "discussion_comment",
        "issue_comment",
        "issues",
        "pull_request_target",
        "workflow_run",
    }
)

EXPRESSION = re.compile(r"\$\{\{(.*?)\}\}", re.DOTALL)
IN_BRACKETS = re.compile(r"\s*\[\s*'?([^'\]]*?)'?\s*\]")
# What leads to a stranger's code.
THEIR_CODE = re.compile(
    r"github\.head_ref"
    r"|github\.event\.number"
    r"|github\.event\.issue\.number"
    r"|github\.event\.pull_request\.(?:head|number|merge_commit_sha)"
    r"|github\.event\.workflow_run\.(?:head_|pull_requests)"
)
# What a stranger can write runs as a command when it's put into a script. So
# only these parts of an event are fine there: numbers, fixed words, commits and
# names that GitHub limits to plain letters.
EVENT_PART = re.compile(r"\bgithub\.event((?:\.[\w*-]+)*)")
WHOLE = re.compile(r"\bgithub\.head_ref\b|\bgithub\s*\)")
PLAIN_PARTS = re.compile(
    r"\.(?:repository|pull_request\.base)\..+"
    r"|.*\.(?:number|id|sha|head_sha|merge_commit_sha|before|after|login|full_name"
    r"|action|state|status|conclusion|event|author_association|draft|merged|fork"
    r"|run_number|run_attempt|created_at|updated_at)"
)
# These only answer true or false.
YES_OR_NO = re.compile(r"\b(?:contains|startswith|endswith)\([^()]*\)")
# What a checkout can name and still get the owner's own code.
OWN_CODE = re.compile(
    r"\s*github\.(?:sha|ref|ref_name|base_ref|repository|event\.repository\.[\w.]+"
    r"|event\.pull_request\.base\.[\w.]+)\s*"
)
GETS_CODE = re.compile(
    r"\bgh\s+pr\s+checkout\b|\brefs/pull/|\bpull/[^\s/]+/(?:head|merge)\b"
)
# A command goes on after a backslash at the end of its line.
GOES_ON = re.compile(r"\\\n")
GIT_MOVES = re.compile(
    r"\bgit\b[^\n;|&]*\b(?:fetch|checkout|switch|pull|clone|merge|reset|worktree)\b"
    r"[^\n]*"
)
# What a call handed to this workflow. A bare inputs means all of it.
INPUT = re.compile(
    r"(?<![\w.-])inputs\b(?:\s*\.\s*([\w-]+)|\s*\[\s*'([^'\]]*)'\s*\])?",
    re.IGNORECASE,
)
# A call can hand on a stranger's words, the way to a stranger's code, or both.
# In the called workflow, one of these stands for what came.
THEIR_TITLE = "github.event.issue.title"
THEIR_NUMBER = "github.event.pull_request.number"
KEY = re.compile(r"\bsecrets\b(?!\s*\.\s*github_token\b)")
# Only work from the repo itself gets past one of these conditions. A branch
# name isn't one of them, because a stranger can call a branch main too.
FROM_HERE = re.compile(
    r"github\.event\.(?:pull_request\.head\.repo|workflow_run\.head_repository)"
    r"\.(?:full_name\s*==\s*github\.repository\b|fork\s*==\s*false\b)"
    r"|github\.event\.workflow_run\.event\s*==\s*'(?:push|schedule)'"
)

RUNS_CODE = "a job that has keys can get a pull request's code."
RUNS_WORDS = "a job that has keys puts a stranger's words into a script."
ADVICE = {
    RUNS_CODE: (
        "Run checks on pull_request, where a stranger's code gets no keys. If the "
        "job needs them, let it start only for this repo's own pull requests, with "
        "if: github.event.pull_request.head.repo.full_name == github.repository"
    ),
    RUNS_WORDS: (
        "Put the words in an env setting and use that in the script, in quotes. "
        "Then they stay words and can't become a command."
    ),
}


# The names of a workflow's inputs, each with what stands for its value.
Given = frozenset[tuple[str, str]]


@dataclass(frozen=True)
class Problem:
    """One place where a stranger could reach a key."""

    file: str
    line: int
    reason: str


@dataclass(frozen=True)
class Report:
    """The answer, and the words that explain it."""

    problems: tuple[Problem, ...]
    # Files that couldn't be read, so nobody knows what they do.
    unread: tuple[str, ...]
    text: str


def get(node: Node | None, name: str) -> Node | None:
    """Return a value by name, or None when it isn't there."""
    return node.items.get(name) if isinstance(node, Mapping) else None


def text_of(node: Node | None) -> str:
    """Return the text of one value, or nothing when it isn't one."""
    return node.text if isinstance(node, Scalar) else ""


def words(node: Node | None) -> Iterator[Scalar]:
    """Return every single value inside a node."""
    if isinstance(node, Scalar):
        yield node
    elif isinstance(node, Mapping):
        for item in node.items.values():
            yield from words(item)
    elif isinstance(node, Sequence):
        for item in node.items:
            yield from words(item)


def located(text: str) -> Iterator[tuple[int, str]]:
    """Return each ${{ }}, with the place where it starts.

    They come back in the one spelling that the patterns know. GitHub doesn't
    mind capitals, and reads github['head_ref'] like github.head_ref.
    """
    for match in EXPRESSION.finditer(text):
        dotted = IN_BRACKETS.sub(r".\1", match[1])
        spelled = re.sub(r"\s*\.\s*", ".", dotted).lower()
        yield match.start(), spelled


def expressions(text: str) -> list[str]:
    """Return what stands in each ${{ }}."""
    return [expression for _, expression in located(text)]


def holds_their_words(expression: str) -> bool:
    """Say whether an expression could turn into words a stranger picked."""
    left = YES_OR_NO.sub("", expression)
    parts = EVENT_PART.findall(left)
    return WHOLE.search(left) is not None or not all(map(PLAIN_PARTS.fullmatch, parts))


def mentions(pattern: re.Pattern[str], text: str) -> bool:
    """Say whether an expression in a text holds a pattern."""
    return any(map(pattern.search, expressions(text)))


def starts(workflow: Node) -> set[str]:
    """Return what sets a workflow off, however it's written."""
    on = get(workflow, "on")
    if isinstance(on, Mapping):
        return set(on.items)
    return {word.text for word in words(on)}


def has_keys(workflow: Node, job: Node) -> bool:
    """Say whether a job holds a secret, or a token that can change something."""
    parts = [get(workflow, "env"), job]
    if any(mentions(KEY, word.text) for part in parts for word in words(part)):
        return True
    if text_of(get(job, "secrets")) == "inherit":
        return True
    allowed = get(job, "permissions") or get(workflow, "permissions")
    if allowed is None:
        # Nobody said, so the token gets the repo's default, which can be write.
        return True
    return any("write" in word.text for word in words(allowed))


def only_from_here(node: Node) -> bool:
    """Say whether a condition keeps pull requests from other repos out."""
    condition = text_of(get(node, "if"))
    turned_around = "||" in condition or "!(" in condition
    return not turned_around and FROM_HERE.search(condition) is not None


def names_their_code(place: Scalar) -> bool:
    """Say whether a checkout could get something other than the owner's code."""
    named = expressions(place.text)
    return "refs/pull/" in place.text or not all(map(OWN_CODE.fullmatch, named))


def their_settings(nodes: list[Node]) -> Iterator[str]:
    """Return the settings that lead to a stranger's code, ready for a pattern."""
    for node in nodes:
        settings = get(node, "env")
        if isinstance(settings, Mapping):
            for name, value in settings.items.items():
                if mentions(THEIR_CODE, text_of(value)):
                    yield re.escape(name)


def script_gets_code(script: str, settings: list[str]) -> bool:
    """Say whether commands fetch a stranger's code."""
    script = GOES_ON.sub(" ", script)
    if GETS_CODE.search(script):
        return True
    moves = " ".join(match[0] for match in GIT_MOVES.finditer(script))
    used = any(re.search(r"\$\{?" + name + r"\b", moves) for name in settings)
    return used or mentions(THEIR_CODE, moves)


def check_step(step: Node, settings: list[str]) -> Iterator[tuple[int, str]]:
    """Name what's wrong with one step of a job that has keys."""
    inputs = get(step, "with")
    if "/checkout@" in text_of(get(step, "uses")):
        for name in ("repository", "ref"):
            place = get(inputs, name)
            if isinstance(place, Scalar) and names_their_code(place):
                yield place.line, RUNS_CODE
                break
    script = get(step, "run") or get(inputs, "script")
    if isinstance(script, Scalar):
        if script_gets_code(script.text, settings):
            yield script.line, RUNS_CODE
        for at, expression in located(script.text):
            if holds_their_words(expression):
                yield script.line_at(at), RUNS_WORDS


def check_job(workflow: Node, job: Node) -> Iterator[tuple[int, str]]:
    """Name what's wrong with one job that a stranger can set off."""
    if only_from_here(job) or not has_keys(workflow, job):
        return
    steps = get(job, "steps")
    for step in steps.items if isinstance(steps, Sequence) else []:
        if not only_from_here(step):
            yield from check_step(step, list(their_settings([workflow, job, step])))


def jobs_of(workflow: Node) -> list[Node]:
    """Return a workflow's jobs."""
    jobs = get(workflow, "jobs")
    return list(jobs.items.values()) if isinstance(jobs, Mapping) else []


def strangers_part(text: str) -> Iterator[str]:
    """Return what stands for a stranger's part in a text, if it has one."""
    if any(map(holds_their_words, expressions(text))):
        yield THEIR_TITLE
    if mentions(THEIR_CODE, text):
        yield THEIR_NUMBER


def handed_on(values: Node | None) -> Given:
    """Return the names whose value comes from a stranger, and what it stands for."""
    named = values.items if isinstance(values, Mapping) else {}
    return frozenset(
        (name.lower(), part)
        for name, value in named.items()
        for word in words(value)
        for part in strangers_part(word.text)
    )


def fill(node: Node, given: Given) -> Node:
    """Put what a call handed over in the place of each input."""
    if isinstance(node, Mapping):
        filled = {name: fill(item, given) for name, item in node.items.items()}
        return Mapping(filled, node.line)
    if isinstance(node, Sequence):
        return Sequence([fill(item, given) for item in node.items], node.line)

    def swap(match: re.Match[str]) -> str:
        name = (match[1] or match[2] or "").lower()
        parts = sorted(part for known, part in given if name in {"", known})
        # The line breaks stay, so that every line keeps its number.
        breaks = re.sub(rf"[^\n{FOLD}]", "", match[0])
        return " || ".join(parts) + breaks if parts else match[0]

    text = EXPRESSION.sub(lambda match: INPUT.sub(swap, match[0]), node.text)
    return Scalar(text, node.line)


def reached_with_keys(workflows: dict[str, Node]) -> dict[str, Node]:
    """Return the workflows a stranger can set off with keys, through others too.

    Each one comes back with its inputs filled in. A workflow that's called again
    with something new is read again, until nothing new comes.
    """
    given = {
        name: handed_on(get(get(get(workflow, "on"), "workflow_call"), "inputs"))
        for name, workflow in workflows.items()
    }
    reached: dict[str, Node] = {}
    waiting = [
        name
        for name, workflow in workflows.items()
        if starts(workflow) & STARTS_WITH_KEYS
    ]
    while waiting:
        name = waiting.pop()
        reached[name] = fill(workflows[name], given[name])
        for job in jobs_of(reached[name]):
            called = text_of(get(job, "uses")).removeprefix(f"./{FOLDER.as_posix()}/")
            if only_from_here(job) or called not in workflows:
                continue
            brought = handed_on(get(job, "with"))
            if called not in reached or not brought <= given[called]:
                given[called] |= brought
                waiting.append(called)
    return reached


def find_problems(workflows: dict[str, Node]) -> list[Problem]:
    """Name each place where a stranger could reach a key."""
    return [
        Problem(name, line, reason)
        for name, workflow in sorted(reached_with_keys(workflows).items())
        for job in jobs_of(workflow)
        for line, reason in check_job(workflow, job)
    ]


def read_all(folder: Path) -> tuple[dict[str, Node], tuple[str, ...]]:
    """Read every workflow in a folder, and say which ones can't be read."""
    workflows, unread = {}, []
    for path in sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]):
        name = show_hidden(path.name)
        try:
            workflows[path.name] = read_workflow(path.read_text(encoding="utf-8"))
        except UnreadableError as error:
            unread.append(f"{name}, {error}")
        except (OSError, UnicodeDecodeError):
            unread.append(f"{name} isn't readable text")
    return workflows, tuple(unread)


def explain(problems: list[Problem]) -> Iterator[str]:
    """Write the lines that say no, with what to do about each kind."""
    if problems:
        yield "Stop. A stranger's pull request could reach this repo's keys."
    for problem in problems:
        yield f"- {show_hidden(problem.file)}, line {problem.line}: {problem.reason}"
    reasons = {problem.reason for problem in problems}
    yield from (advice for reason, advice in ADVICE.items() if reason in reasons)


def all_fine(count: int) -> str:
    """Write the answer that says yes, and promise no more than was checked."""
    if not count:
        return "There are no workflows here."
    checked = "1 workflow" if count == 1 else f"{count} workflows"
    return (
        f"Checked {checked}. No job that has keys gets a stranger's pull request, "
        "as far as these checks can tell."
    )


def check_workflows(repo: Path) -> Report:
    """Check every workflow in a repo."""
    workflows, unread = read_all(repo / FOLDER)
    problems = find_problems(workflows)
    lines = list(explain(problems))
    if unread:
        lines.append("Not checked, so read these yourself:")
        lines.extend(f"- {file}." for file in unread)
    text = "\n".join(lines) or all_fine(len(workflows))
    return Report(tuple(problems), unread, text)
