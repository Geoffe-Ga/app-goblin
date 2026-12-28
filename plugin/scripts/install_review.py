"""Install the Claude reviewer in an app's repo."""

import argparse
import re
import sys
from pathlib import Path
from typing import NamedTuple

from goblin.safety.workflow_reader import Mapping, Reader, Scalar, UnreadableError

TEMPLATES = Path(__file__).resolve().parent.parent / "templates" / "review"
TARGETS = {
    "claude-review.yml.tmpl": ".github/workflows/claude-review.yml",
    "review-rules.md.tmpl": ".github/review-rules.md",
    "gather.sh.tmpl": "scripts/review/gather.sh",
    "post.sh.tmpl": "scripts/review/post.sh",
    "set_rules_aside.sh.tmpl": "scripts/review/set_rules_aside.sh",
    "set_status.sh.tmpl": "scripts/review/set_status.sh",
    "verdict.py.tmpl": "scripts/review/verdict.py",
}
ONE_LINE = re.compile(r"[^\x00-\x1f\x7f\"\\]{1,100}")
ON = re.compile(r"^(['\"]?)on\1[ \t]*:(?P<value>[ \t].*|\r?)$", re.MULTILINE)
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}")

BAD_APP_NAME = "the app's name must be one line with no quotes"
BAD_CI_NAME = "the checks' name must be one line with no quotes"
BAD_BRANCH = "the main branch has a name this can't use"
NOT_A_REPO = "{} isn't a repo"
NO_CHECKS = "there's no workflow named {} that runs on pull requests"
UNREADABLE = "{} says when it runs in a way this can't read: {}"
OUTSIDE = "{} leads outside the repo"
SECOND_REVIEW = (
    "{} already has Claude review every pull request, so each would get two. "
    "Take that file out first, or add --keep-other-review to have both"
)
CLAUDE = "anthropics/claude-code-action"
CHANGED = "these files are already there and differ: {}"


class CannotInstallError(ValueError):
    """The reviewer can't be installed, and the message says why."""


class Settings(NamedTuple):
    """What differs from one app to the next."""

    app_name: str
    ci_workflow: str
    main_branch: str


def render(settings: Settings) -> dict[str, str]:
    """Return each file's place in the app and its text."""
    for pattern, value, problem in (
        (ONE_LINE, settings.app_name, BAD_APP_NAME),
        (ONE_LINE, settings.ci_workflow, BAD_CI_NAME),
        (BRANCH, settings.main_branch, BAD_BRANCH),
    ):
        if not pattern.fullmatch(value):
            raise CannotInstallError(problem)
    values = {
        f"__{field.upper()}__": value for field, value in settings._asdict().items()
    }
    # One pass, so a value that looks like a blank is never filled in itself.
    blank = re.compile("|".join(values))
    return {
        target: blank.sub(
            lambda found: values[found[0]],
            (TEMPLATES / template).read_text(encoding="utf-8"),
        )
        for template, target in TARGETS.items()
    }


def triggers(workflow: str) -> set[str]:
    """Return what starts a workflow, however its `on` is written.

    That's a word, a list or a map. The rest of the file isn't read, so a rare
    mark somewhere else in it doesn't matter.

    Raises:
        UnreadableError: The `on` uses something the reader doesn't know.
    """
    found = ON.search(workflow)
    if found is None:
        return set()
    # The reader keeps the whole file, so an error names the right line.
    reader = Reader(workflow)
    reader.at = workflow.count("\n", 0, found.start())
    on = reader.value(found["value"].strip(), 0)
    if isinstance(on, Scalar):
        return {on.text}
    if isinstance(on, Mapping):
        return set(on.items)
    return {item.text for item in on.items if isinstance(item, Scalar)}


def has_checks(repo: Path, name: str) -> bool:
    """Tell whether a workflow with this name runs on pull requests.

    Raises:
        CannotInstallError: What starts that workflow can't be read.
    """
    title = re.compile(rf"^name:\s*(['\"]?){re.escape(name)}\1\s*(#.*)?$", re.MULTILINE)
    for path in sorted((repo / ".github" / "workflows").glob("*.y*ml")):
        text = path.read_text(encoding="utf-8", errors="replace")
        try:
            if title.search(text) and "pull_request" in triggers(text):
                return True
        except UnreadableError as error:
            raise CannotInstallError(UNREADABLE.format(path.name, error)) from error
    return False


def find_other_review(repo: Path) -> str | None:
    """Return the workflow that already has Claude review pull requests, if any.

    One that only answers when somebody mentions Claude starts on something else.

    Raises:
        CannotInstallError: What starts such a workflow can't be read.
    """
    for path in sorted((repo / ".github" / "workflows").glob("*.y*ml")):
        name = path.relative_to(repo).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        if name in TARGETS.values() or CLAUDE not in text:
            continue
        try:
            if triggers(text) & {"pull_request", "pull_request_target"}:
                return name
        except UnreadableError as error:
            raise CannotInstallError(UNREADABLE.format(path.name, error)) from error
    return None


def check_folder(repo: Path) -> None:
    """Refuse a folder that isn't a repo."""
    if not (repo / ".git").exists():
        raise CannotInstallError(NOT_A_REPO.format(repo))


def check_repo(repo: Path, ci_workflow: str) -> None:
    """Refuse a place where the review could never run."""
    check_folder(repo)
    if not has_checks(repo, ci_workflow):
        raise CannotInstallError(NO_CHECKS.format(ci_workflow))


def write(repo: Path, files: dict[str, bytes]) -> None:
    """Write the files, and let the scripts among them run."""
    for name, content in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        if path.suffix == ".sh":
            path.chmod(0o755)


def put(repo: Path, files: dict[str, bytes], *, replace: bool = False) -> list[str]:
    """Write files into an app's repo and return the ones that changed.

    Raises:
        CannotInstallError: Something is in the way. Nothing was written.
    """
    check_folder(repo)
    for name in files:
        if not (repo / name).resolve().is_relative_to(repo.resolve()):
            raise CannotInstallError(OUTSIDE.format(name))
    there = {
        name: (repo / name).read_bytes() for name in files if (repo / name).exists()
    }
    to_write = {name: new for name, new in files.items() if there.get(name) != new}
    differ = sorted(to_write.keys() & there.keys())
    if differ and not replace:
        raise CannotInstallError(CHANGED.format(", ".join(differ)))
    write(repo, to_write)
    return list(to_write)


def install(
    repo: Path, settings: Settings, *, replace: bool = False, beside: bool = False
) -> list[str]:
    """Write the reviewer's files and return the ones that changed.

    With `beside`, another Claude review in the same repo is no reason to stop.

    Raises:
        CannotInstallError: Something is in the way. Nothing was written.
    """
    files = {name: text.encode() for name, text in render(settings).items()}
    check_repo(repo, settings.ci_workflow)
    other = None if beside else find_other_review(repo)
    if other:
        raise CannotInstallError(SECOND_REVIEW.format(other))
    return put(repo, files, replace=replace)


def main(argv: list[str] | None = None) -> int:
    """Install the reviewer and say what comes next."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--app-name", required=True)
    parser.add_argument("--ci-workflow", default="CI")
    parser.add_argument("--main-branch", default="main")
    parser.add_argument(
        "--replace", action="store_true", help="replace files that differ"
    )
    parser.add_argument(
        "--keep-other-review",
        action="store_true",
        help="install it beside another workflow that has Claude review",
    )
    options = parser.parse_args(argv)
    settings = Settings(options.app_name, options.ci_workflow, options.main_branch)
    try:
        written = install(
            options.repo,
            settings,
            replace=options.replace,
            beside=options.keep_other_review,
        )
    except CannotInstallError as error:
        print(f"Nothing was installed: {error}", file=sys.stderr)
        return 1
    if not written:
        print("The reviewer is already installed.")
        return 0
    for name in written:
        print(f"Wrote {name}")
    print(
        "The review starts once these files are on "
        f"{settings.main_branch} and the token is saved."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
