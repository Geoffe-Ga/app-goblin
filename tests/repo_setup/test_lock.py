"""The lock goes on once, only when a review can pass, and never around GitHub."""

import pytest
import repo_setup
import reviewer_status
from goblin.setup.lock import REVIEW, RULES

from tests.github.fake import Answer
from tests.repo_setup.conftest import Repo

RULESETS = "/repos/o/r/rulesets"
UPGRADE = "Upgrade to GitHub Pro or make this repository public to enable this feature."


def protect(repo: Repo, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    """Run the command, and return its exit code and what it said."""
    code = repo_setup.main(["protect", "--repo", "o/r"], api=repo.fake.url)
    said = capsys.readouterr()
    return code, said.out + said.err


def test_a_connected_repo_gets_one_lock(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """It asks for a pull request and a passed review, on the main branch."""
    repo.connect_reviewer()
    repo.fake.on("POST", RULESETS, Answer(201, {"id": 1}))

    code, said = protect(repo, capsys)

    assert code == 0
    assert said.startswith("The main branch is locked.")
    assert repo.fake.changes() == [("POST", RULESETS, RULES)]


def test_the_lock_asks_for_the_review_and_no_approval() -> None:
    """Nobody can approve their own pull request, so one would lock them out."""
    rules = {rule["type"]: rule.get("parameters", {}) for rule in RULES["rules"]}

    assert RULES["enforcement"] == "active"
    assert RULES["conditions"]["ref_name"]["include"] == ["~DEFAULT_BRANCH"]
    assert set(rules) == {
        "deletion",
        "non_fast_forward",
        "pull_request",
        "required_status_checks",
    }
    assert rules["pull_request"]["required_approving_review_count"] == 0
    assert rules["required_status_checks"]["required_status_checks"] == [
        {"context": REVIEW}
    ]
    assert REVIEW == reviewer_status.STATUS_NAME


def test_a_locked_repo_gets_no_second_lock(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Running it again changes nothing."""
    repo.connect_reviewer()
    repo.lock()

    code, said = protect(repo, capsys)

    assert code == 0
    assert "GitHub protects the main branch" in said
    assert not repo.fake.changes()


def test_without_a_reviewer_the_lock_would_shut_everyone_out(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The lock waits for a review that can't come."""
    code, said = protect(repo, capsys)

    assert code == 1
    assert "nothing could be merged" in said
    assert not repo.fake.changes()


@pytest.mark.parametrize(
    ("refusal", "said_first"),
    [
        (UPGRADE, "GitHub can't protect the main branch here"),
        ("Resource not accessible by integration", "It isn't clear whether"),
    ],
)
def test_a_lock_that_is_out_of_reach_is_explained(
    repo: Repo, capsys: pytest.CaptureFixture[str], refusal: str, said_first: str
) -> None:
    """A free private repo also hears which ways are left."""
    repo.connect_reviewer()
    repo.set_rules(Answer(403, {"message": refusal}))

    code, said = protect(repo, capsys)

    assert code == 1
    assert said.startswith(said_first)
    assert ("\n- Make the repo public." in said) == (refusal == UPGRADE)
    assert not repo.fake.changes()


@pytest.mark.parametrize("status", [403, 404])
def test_a_session_without_the_right_hands_it_to_the_person(
    repo: Repo, capsys: pytest.CaptureFixture[str], status: int
) -> None:
    """Settings take more rights than code does."""
    repo.connect_reviewer()
    repo.fake.on("POST", RULESETS, Answer(status, {"message": "Not for you"}))

    code, said = protect(repo, capsys)

    assert code == 1
    assert "https://github.com/o/r/settings/rules" in said
    assert "references/protection.md" in said


def test_a_rate_limit_is_not_handed_to_the_person(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Running it again later is enough."""
    repo.connect_reviewer()
    limit = Answer(403, {"message": "API rate limit exceeded"})
    repo.fake.on("POST", RULESETS, limit)

    code, said = protect(repo, capsys)

    assert code == 1
    assert "API rate limit exceeded" in said
    assert "settings/rules" not in said


def test_any_other_failure_stays_what_it_is(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A broken GitHub isn't a missing right, and doing it by hand won't help."""
    repo.connect_reviewer()
    repo.fake.on("POST", RULESETS, Answer(422, {"message": "Invalid rule"}))

    code, said = protect(repo, capsys)

    assert code == 1
    assert "Invalid rule" in said
    assert "references/protection.md" not in said
