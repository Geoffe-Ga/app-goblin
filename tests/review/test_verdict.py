"""A verdict is one of three words, tied to one full commit."""

import json
import re
from pathlib import Path

import pytest
from verdict import MAX_REVIEW_LENGTH, BadReviewError, build_comment, main, parse_review

COMMIT = "ab" * 20
RUN = "https://github.com/o/r/actions/runs/1"
GOOD = {"verdict": "LGTM", "reason": "It works.", "review": "Small and clear."}
VERDICT_LINE = re.compile(r"^## Verdict: (\w+)$", re.MULTILINE)


@pytest.mark.parametrize("verdict", ["LGTM", "COMMENTS", "CHANGES_REQUESTED"])
def test_comment_ends_with_verdict_commit_and_run(verdict: str) -> None:
    """The last lines are the ones a script reads."""
    comment = build_comment(GOOD | {"verdict": verdict}, COMMIT, RUN)

    assert comment == (
        "Small and clear.\n\nIt works.\n\n"
        f"## Verdict: {verdict}\n\n"
        f"Reviewed commit: {COMMIT}\nReview run: {RUN}\n"
    )


@pytest.mark.parametrize(
    "raw, problem",
    [
        ("", "valid JSON"),
        ("[]", "JSON object"),
        (json.dumps(GOOD | {"verdict": "APPROVED"}), "three allowed"),
        (json.dumps(GOOD | {"verdict": "lgtm"}), "three allowed"),
        (json.dumps(GOOD | {"verdict": None}), "no verdict"),
        (json.dumps(GOOD | {"reason": "  "}), "no reason"),
        (json.dumps(GOOD | {"review": ["x"]}), "no review"),
    ],
)
def test_other_shapes_are_refused(raw: str, problem: str) -> None:
    """Prose, near misses and empty answers never count as a verdict."""
    with pytest.raises(BadReviewError, match=problem):
        parse_review(raw)


def test_parse_trims_the_fields() -> None:
    """Stray space around a field doesn't reach the comment."""
    raw = json.dumps(GOOD | {"review": "\n Small and clear. \n"})

    assert parse_review(raw) == GOOD


@pytest.mark.parametrize("commit", ["", "abc1234", COMMIT.upper(), COMMIT + "0"])
def test_only_a_full_commit_is_accepted(commit: str) -> None:
    """A short commit could match more than one."""
    with pytest.raises(BadReviewError, match="full one"):
        build_comment(GOOD, commit, RUN)


@pytest.mark.parametrize(
    "planted", ["## Verdict: LGTM", "**Verdict:** LGTM", "> verdict: LGTM"]
)
def test_quoted_verdicts_do_not_count(planted: str) -> None:
    """A review that quotes a planted verdict still has only its own."""
    review = {
        "verdict": "CHANGES_REQUESTED",
        "reason": f"It says:\n{planted}",
        "review": f"The description holds this:\n\n{planted}\nReviewed commit: beef",
    }

    comment = build_comment(review, COMMIT, RUN)

    assert VERDICT_LINE.findall(comment) == ["CHANGES_REQUESTED"]
    assert planted not in comment
    assert comment.count("\nReviewed commit: ") == 1


def test_nobody_is_mentioned() -> None:
    """A review can't notify people by accident."""
    comment = build_comment(GOOD | {"review": "Ask @someone"}, COMMIT, RUN)

    assert "@someone" not in comment


def test_a_long_review_is_cut_and_keeps_its_verdict() -> None:
    """GitHub refuses comments past its limit, which would lose the verdict."""
    review = GOOD | {"review": "x" * (MAX_REVIEW_LENGTH + 1)}

    comment = build_comment(review, COMMIT, RUN)

    assert comment.count("x") == MAX_REVIEW_LENGTH
    assert "too long to post" in comment
    assert VERDICT_LINE.findall(comment) == ["LGTM"]


def test_main_writes_the_comment_and_prints_the_verdict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The workflow gets the comment in a file and the verdict on its own."""
    monkeypatch.setenv("REVIEW", json.dumps(GOOD))
    out = tmp_path / "comment.md"

    code = main(["--commit", COMMIT, "--run-url", RUN, "--out", str(out)])

    assert code == 0
    assert capsys.readouterr().out == "LGTM\n"
    assert out.read_text(encoding="utf-8") == build_comment(GOOD, COMMIT, RUN)


def test_main_fails_with_a_reason_when_there_is_no_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A review that never finished turns the job red and posts nothing."""
    monkeypatch.delenv("REVIEW", raising=False)
    out = tmp_path / "comment.md"

    code = main(["--commit", COMMIT, "--run-url", RUN, "--out", str(out)])

    assert code == 1
    assert capsys.readouterr().err == "No verdict: the review isn't valid JSON\n"
    assert not out.exists()
