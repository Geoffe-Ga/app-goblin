"""Read a review's verdict, and refuse any comment that isn't exactly one."""

import re
from typing import NamedTuple

NO_VERDICT = "the comment doesn't end with a verdict"
TWO_VERDICTS = "the comment holds more than one verdict"
NO_COMMIT = "the verdict doesn't name one full commit"
NO_RUN = "the verdict doesn't link its review run"

VERDICT_LINE = re.compile(r"^## Verdict: ", re.MULTILINE)
ENDING = re.compile(
    r"^## Verdict: (?P<word>LGTM|COMMENTS|CHANGES_REQUESTED)\n\n"
    r"Reviewed commit: (?P<commit>[^\n]*)\n"
    r"Review run: (?P<run>[^\n]*)\s*\Z",
    re.MULTILINE,
)
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")
RUN = re.compile(
    r"https://github\.com/(?P<repo>[\w.-]+/[\w.-]+)/actions/runs/(?P<id>[0-9]+)",
    re.ASCII,
)


class NotAVerdictError(ValueError):
    """The comment isn't a verdict that can be trusted, and the message says why."""


class Verdict(NamedTuple):
    """What the reviewer decided, about which commit, and in which run."""

    word: str
    commit: str
    repo: str
    run_id: int


def read_verdict(comment: str) -> Verdict:
    """Return the verdict that ends a comment.

    This reads the form only. It doesn't show who wrote the comment.

    Raises:
        NotAVerdictError: The comment isn't in the form the review posts.
    """
    text = comment.replace("\r\n", "\n")
    ending = ENDING.search(text)
    if ending is None:
        raise NotAVerdictError(NO_VERDICT)
    if len(VERDICT_LINE.findall(text)) > 1:
        raise NotAVerdictError(TWO_VERDICTS)
    if not FULL_COMMIT.fullmatch(ending["commit"]):
        raise NotAVerdictError(NO_COMMIT)
    run = RUN.fullmatch(ending["run"].rstrip())
    if run is None:
        raise NotAVerdictError(NO_RUN)
    return Verdict(ending["word"], ending["commit"], run["repo"], int(run["id"]))
