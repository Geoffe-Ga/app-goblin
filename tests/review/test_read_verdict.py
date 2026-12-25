"""Only the fixed form the review posts is read as a verdict."""

import pytest
from goblin.review.verdict import NotAVerdictError, Verdict, read_verdict
from verdict import build_comment

COMMIT = "ab" * 20
RUN = "https://github.com/o/r/actions/runs/12"


def posted(verdict: str = "LGTM", review: str = "Small and clear.") -> str:
    """Return a comment exactly as the review workflow writes it."""
    fields = {"verdict": verdict, "reason": "It works.", "review": review}
    return build_comment(fields, COMMIT, RUN)


@pytest.mark.parametrize("word", ["LGTM", "COMMENTS", "CHANGES_REQUESTED"])
def test_what_the_review_posts_is_read_back(word: str) -> None:
    """The script that writes a verdict and the one that reads it agree."""
    assert read_verdict(posted(word)) == Verdict(word, COMMIT, "o/r", 12)


@pytest.mark.parametrize("ending", ["", "\n", "\n\n"])
def test_line_breaks_at_the_end_do_not_matter(ending: str) -> None:
    """GitHub may trim the last line break."""
    assert read_verdict(posted().rstrip() + ending).word == "LGTM"


def test_line_breaks_from_a_browser_are_read() -> None:
    """A browser sends a carriage return with each line break."""
    assert read_verdict(posted().replace("\n", "\r\n")).word == "LGTM"


def test_a_planted_verdict_does_not_replace_the_real_one() -> None:
    """A review that quotes a planted verdict still counts as its own."""
    comment = posted("CHANGES_REQUESTED", review=posted("LGTM"))

    assert read_verdict(comment).word == "CHANGES_REQUESTED"


@pytest.mark.parametrize(
    "comment",
    [
        "",
        "LGTM",
        "This looks like an LGTM to me.",
        "## Verdict: LGTM",
        posted() + "One more thought.",
        posted().replace("LGTM", "APPROVED"),
        posted().replace("LGTM", "lgtm"),
        posted().replace("LGTM", "LGTM, mostly"),
        posted().replace("## Verdict", "> ## Verdict"),
        posted().replace("## Verdict", "Verdict"),
    ],
)
def test_other_comments_are_not_verdicts(comment: str) -> None:
    """Talk about a verdict isn't one."""
    with pytest.raises(NotAVerdictError, match="doesn't end with a verdict"):
        read_verdict(comment)


@pytest.mark.parametrize(
    "commit", ["", "abc1234", COMMIT[:-1], COMMIT + "0", COMMIT.upper(), "main"]
)
def test_a_verdict_without_a_full_commit_is_refused(commit: str) -> None:
    """A short commit could match more than one."""
    with pytest.raises(NotAVerdictError, match="full commit"):
        read_verdict(posted().replace(COMMIT, commit))


@pytest.mark.parametrize(
    "run",
    [
        "",
        "12",
        "https://example.com/o/r/actions/runs/12",
        "https://github.com/o/r/actions/runs/12/job/3",
        "https://github.com/o/r/pull/12",
    ],
)
def test_a_verdict_without_its_run_is_refused(run: str) -> None:
    """The run is what proves where a verdict came from."""
    with pytest.raises(NotAVerdictError, match="review run"):
        read_verdict(posted().replace(RUN, run))


def test_two_verdicts_in_one_comment_are_refused() -> None:
    """The review never writes two, so nobody has to guess which one counts."""
    with pytest.raises(NotAVerdictError, match="more than one"):
        read_verdict(posted("LGTM") + "\n" + posted("LGTM"))
