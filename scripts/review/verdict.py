"""Turn the reviewer's structured answer into one comment tied to one commit."""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

VERDICTS = ("LGTM", "COMMENTS", "CHANGES_REQUESTED")
MAX_REVIEW_LENGTH = 60_000
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")
LOOKS_LIKE_VERDICT = re.compile(
    r"^([\s#*>_-]*)(verdict|reviewed commit|review run)\b", re.IGNORECASE | re.MULTILINE
)

NOT_JSON = "the review isn't valid JSON"
NOT_AN_OBJECT = "the review isn't a JSON object"
MISSING_FIELD = "the review has no {}"
UNKNOWN_VERDICT = "the verdict isn't one of the three allowed"
SHORT_COMMIT = "the commit isn't a full one"


class BadReviewError(ValueError):
    """The reviewer's answer can't be trusted as a verdict."""


def parse_review(raw: str) -> dict[str, str]:
    """Read the reviewer's JSON, and refuse anything but the agreed shape."""
    try:
        answer: Any = json.loads(raw)
    except json.JSONDecodeError as error:
        raise BadReviewError(NOT_JSON) from error
    if not isinstance(answer, dict):
        raise BadReviewError(NOT_AN_OBJECT)
    fields = {}
    for name in ("verdict", "reason", "review"):
        value = answer.get(name)
        if not isinstance(value, str) or not value.strip():
            raise BadReviewError(MISSING_FIELD.format(name))
        fields[name] = value.strip()
    if fields["verdict"] not in VERDICTS:
        raise BadReviewError(UNKNOWN_VERDICT)
    return fields


def quiet(text: str) -> str:
    """Stop free text from mentioning people or posing as a verdict line."""
    without_mentions = text.replace("@", "@\u200b")
    return LOOKS_LIKE_VERDICT.sub(r"\1(quoted) \2", without_mentions)


def build_comment(review: dict[str, str], commit: str, run_url: str) -> str:
    """Write the comment, with the three lines a script reads at the end."""
    if not FULL_COMMIT.fullmatch(commit):
        raise BadReviewError(SHORT_COMMIT)
    text = quiet(review["review"])
    if len(text) > MAX_REVIEW_LENGTH:
        text = text[:MAX_REVIEW_LENGTH] + "\n\n(The rest was too long to post.)"
    return (
        f"{text}\n\n{quiet(review['reason'])}\n\n"
        f"## Verdict: {review['verdict']}\n\n"
        f"Reviewed commit: {commit}\n"
        f"Review run: {run_url}\n"
    )


def main(argv: list[str] | None = None) -> int:
    """Write the comment to a file and print the verdict."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--out", required=True, type=Path)
    options = parser.parse_args(argv)
    try:
        review = parse_review(os.environ.get("REVIEW", ""))
        comment = build_comment(review, options.commit, options.run_url)
    except BadReviewError as error:
        print(f"No verdict: {error}", file=sys.stderr)
        return 1
    options.out.write_text(comment, encoding="utf-8")
    print(review["verdict"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
