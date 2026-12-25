"""Each listed repo gets one pull request when the source of its skills moves on."""

import json
import re
import shutil
from pathlib import Path

import pytest

from tests.skill_updates.conftest import ADDRESS, Send
from tests.skill_updates.fake_target import HIDDEN, LOCK, SKILLS, FakeHub, FakeTarget
from tests.test_skill_bundle import commit, git, write


def change(source: Path, words: str, subject: str = "feat: say more") -> None:
    """Change alpha at the source."""
    write(source / SKILLS / "alpha/SKILL.md", words.encode())
    git(source, "add", "--all")
    git(source, "commit", "--quiet", "--message", subject)


def test_a_repo_in_step_is_left_alone(run: Send, hub: FakeHub, one: FakeTarget) -> None:
    """The same files need no pull request."""
    assert run("--send") == "o/one: nothing new to offer.\n"
    assert not hub.changes()
    assert not one.pulls


def test_only_says_what_it_would_do_until_told_to_send(
    run: Send, hub: FakeHub, one: FakeTarget, source: Path
) -> None:
    """A look changes nothing on GitHub."""
    change(source, "newer")

    assert run() == "o/one: would offer alpha.\n"
    assert not hub.changes()
    assert not one.pulls


def test_opens_one_pull_request_with_the_new_files(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """It holds exactly the source's files, and says what changed and why."""
    write(source / SKILLS / "alpha/references/more.md", b"\xffmore\r\n")
    (source / SKILLS / "alpha/scripts/run.sh").unlink()
    change(source, "newer", "feat(alpha): greet @someone `now` (#7)")
    before = one.find("main")

    assert run("--send") == "o/one: opened pull request #1 with alpha.\n"

    pull, branch = one.offer()
    version = git(source, "rev-parse", f"HEAD:{SKILLS}/alpha")
    assert one.git("rev-parse", f"{branch}:{SKILLS}/alpha") == version
    assert one.git("show", f"{branch}:README.md") == "mine"
    assert one.git("log", "--format=%s", f"main..{branch}") == pull["title"]
    assert one.find("main") == before
    assert pull["title"] == "chore(skills): update alpha from its source"
    expected = f"""\
<!-- goblin:skill-update alpha {version} -->

These skills differ from the newest ones at their [source]({ADDRESS}).

**alpha**: `SKILL.md`, `references/more.md` (new), `scripts/run.sh` (removed)

- `feat(alpha): greet @someone <backtick>now<backtick> (#7)`

Nothing outside `.claude/skills` changes. Merge this to take the new versions. \
Close it to keep the ones you have, and you won't be offered these again."""
    assert pull["body"] == expected


def test_a_second_change_updates_the_open_pull_request(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """There's still one, with one more commit and the newest words."""
    change(source, "newer", "feat: first")
    run("--send")
    first = one.find(one.offer()[1])
    change(source, "newest", "feat: second")

    assert run("--send") == "o/one: updated pull request #1 with alpha.\n"

    pull, branch = one.offer()
    assert one.read(branch, f"{SKILLS}/alpha/SKILL.md") == "newest"
    assert one.git("rev-parse", f"{branch}~1") == first
    assert "- `feat: second`\n- `feat: first`\n" in pull["body"]


def test_running_again_changes_nothing(
    run: Send, hub: FakeHub, one: FakeTarget, source: Path
) -> None:
    """The same offer is made once, and words added to it by hand stay."""
    change(source, "newer")
    run("--send")
    words = "Look at the script first.\r\n" + one.pulls[0]["body"].replace("\n", "\r\n")
    one.pulls[0]["body"] = words
    hub.received.clear()

    assert run("--send") == "o/one: left pull request #1 with alpha.\n"
    assert not hub.changes()


def test_keeps_what_someone_added_to_the_branch(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """A later update builds on their commit."""
    change(source, "newer")
    run("--send")
    _, branch = one.offer()
    one.save({"notes.md": b"theirs"}, branch)
    change(source, "newest")

    run("--send")

    assert one.read(branch, "notes.md") == "theirs"
    assert one.read(branch, f"{SKILLS}/alpha/SKILL.md") == "newest"


def test_a_closed_offer_is_not_made_again(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """The next version is a new question, in a new pull request."""
    change(source, "newer")
    run("--send")
    one.pulls[0]["state"] = "closed"

    assert run("--send") == "o/one: nothing new to offer.\n"

    change(source, "newest")
    assert run("--send") == "o/one: opened pull request #2 with alpha.\n"
    first, second = one.pulls
    assert first["head"]["ref"] != second["head"]["ref"]


def test_a_source_that_goes_back_is_followed(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """A version that was merged once is offered again when it's the newest again."""
    for words in ("good", "bad"):
        change(source, words)
        run("--send")
        pull = one.pulls[-1]
        one.git("update-ref", "refs/heads/main", pull["head"]["ref"])
        pull |= {"state": "closed", "merged_at": "2026-01-01T00:00:00Z"}
    assert run("--send") == "o/one: nothing new to offer.\n"

    change(source, "good", "revert: bad words")

    assert run("--send") == "o/one: opened pull request #3 with alpha.\n"
    assert one.read(one.pulls[-1]["head"]["ref"], f"{SKILLS}/alpha/SKILL.md") == "good"


def test_a_closed_offer_holds_for_its_own_skill_only(
    run: Send, one: FakeTarget, source: Path, listing: Path
) -> None:
    """Saying no to alpha says nothing about beta, which is new here."""
    listed = [{"repo": "o/one", "skills": ["alpha", "beta"]}]
    change(source, "newer")
    run("--send")
    one.pulls[0]["state"] = "closed"
    listing.write_text(json.dumps(listed), encoding="utf-8")

    assert run("--send") == "o/one: opened pull request #2 with beta.\n"
    pull = one.pulls[1]
    assert "**beta**: `SKILL.md` (new)\n\nNothing outside" in pull["body"]
    assert one.read(pull["head"]["ref"], f"{SKILLS}/alpha/SKILL.md") != "newer"


def test_counts_more_than_one_skill_in_the_title(
    run: Send, one: FakeTarget, source: Path, listing: Path
) -> None:
    """The description has a part for each of them."""
    listed = [{"repo": "o/one", "skills": ["beta", "alpha"]}]
    listing.write_text(json.dumps(listed), encoding="utf-8")
    change(source, "newer")

    assert run("--send") == "o/one: opened pull request #1 with beta, alpha.\n"
    pull, _ = one.offer()
    assert pull["title"] == "chore(skills): update 2 skills from their source"
    assert re.findall(r"^\*\*(\w+)\*\*", pull["body"], re.MULTILINE) == [
        "beta",
        "alpha",
    ]


def test_goes_on_from_a_run_that_broke_off(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """A branch without a pull request gets one, and no second commit."""
    change(source, "newer")
    run("--send")
    pull, branch = one.offer()
    one.pulls.clear()
    before = one.find(branch)

    assert run("--send") == "o/one: opened pull request #1 with alpha.\n"
    assert one.find(branch) == before
    assert one.offer() == (pull, branch)


def test_other_pull_requests_are_not_its_own(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """Neither other work nor a fork that borrows the name counts."""
    change(source, "newer")
    one.add_pull("feat/work")
    for repo in ({"full_name": "x/one"}, None):
        one.add_pull(
            "skill-updates/x", head={"ref": "skill-updates/x", "sha": "", "repo": repo}
        )

    assert run("--send") == "o/one: opened pull request #4 with alpha.\n"


def test_a_file_that_only_the_repo_has_stays(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """It never was at the source, so the source can't take it away."""
    one.save({f"{SKILLS}/alpha/ours.md": b"ours"})
    change(source, "newer")

    run("--send")

    pull, branch = one.offer()
    assert one.read(branch, f"{SKILLS}/alpha/ours.md") == "ours"
    assert "ours.md" not in pull["body"]


def test_a_script_that_became_runnable_is_an_update(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """The mode of a file is copied with it."""
    (source / SKILLS / "alpha/SKILL.md").chmod(0o755)
    commit(source)

    run("--send")

    _, branch = one.offer()
    listed = one.git("ls-tree", branch, f"{SKILLS}/alpha/SKILL.md")
    assert listed.startswith("100755 ")


@pytest.mark.parametrize(
    "count, rest", [(10, []), (11, ["and 1 more"]), (12, ["and 2 more"])]
)
def test_shows_the_ten_newest_changes(
    run: Send, one: FakeTarget, source: Path, count: int, rest: list[str]
) -> None:
    """A long story is cut short, with a word on how much is left."""
    for number in range(count):
        change(source, f"words {number}", f"feat: {number}")

    run("--send")

    pull, _ = one.offer()
    newest = [f"`feat: {number}`" for number in reversed(range(count))][:10]
    subjects = re.findall(r"^- (.+)$", pull["body"], re.MULTILINE)
    assert subjects == newest + rest


@pytest.mark.parametrize(
    "facts, problem",
    [
        ({"full_name": "o/new"}, "It's o/new now. Change the list."),
        ({"private": True}, "It's private, and the list is public. Take it off."),
        ({"archived": True}, "It's archived, so nobody can change it. Take it off."),
        ({"cut": True}, "It has more files than GitHub lists at once."),
        ({"default_branch": "gone"}, "GitHub answered 404: Not Found"),
    ],
)
def test_refuses_a_repo_that_should_not_be_listed(
    run: Send, one: FakeTarget, source: Path, facts: dict[str, object], problem: str
) -> None:
    """Nothing is written to it."""
    change(source, "newer")
    one.facts |= facts

    assert run("--send", code=1) == f"o/one: {problem}\n"
    assert not one.pulls


@pytest.mark.parametrize(
    "rules",
    [
        [],
        [("deletion", "never"), ("required_status_checks", "never")],
        [("pull_request", "always")],
        [("pull_request", "pull_requests_only")],
        [("pull_request", "exempt")],
        [("pull_request", HIDDEN)],
    ],
)
def test_refuses_a_repo_whose_main_branch_is_open_to_the_key(
    run: Send,
    hub: FakeHub,
    one: FakeTarget,
    source: Path,
    rules: list[tuple[str, str]],
) -> None:
    """The key can't tell branches apart, so the repo's own rules have to."""
    change(source, "newer")
    one.rules = rules

    assert run("--send", code=1) == (
        "o/one: The key could push straight to its main branch. Lock that first, with "
        "the steps in docs/skill-updates.md, at "
        "https://github.com/o/one/settings/rules.\n"
    )
    assert not hub.changes()


def test_one_rule_that_holds_is_enough(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """Rules add up, so one that's hidden or can be set aside takes nothing away."""
    change(source, "newer")
    weaker = [("pull_request", HIDDEN), ("pull_request", "always")]
    one.rules = [*weaker, ("deletion", "never"), LOCK]

    assert run("--send") == "o/one: opened pull request #1 with alpha.\n"


def test_stops_when_github_saves_another_file(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """The branch never points at something the source doesn't hold."""
    change(source, "newer")
    one.facts["blob"] = "0" * 40

    problem = "GitHub saved a file that isn't the one it was sent."
    assert run("--send", code=1) == f"o/one: {problem}\n"
    assert one.git("for-each-ref", "refs/heads/skill-updates") == ""


def test_one_repo_out_of_reach_does_not_stop_the_others(
    run: Send, one: FakeTarget, source: Path, listing: Path
) -> None:
    """The run still fails, so somebody looks at it."""
    names = ["o/gone", "o/one"]
    listed = [{"repo": name, "skills": ["alpha"]} for name in names]
    listing.write_text(json.dumps(listed), encoding="utf-8")
    change(source, "newer")

    assert run("--send", code=1) == "o/gone: GitHub answered 404: Not Found\n"
    assert len(one.pulls) == 1


def test_a_skill_that_is_gone_at_the_source_is_named(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """The copy stays until the owner decides."""
    shutil.rmtree(source / SKILLS / "alpha")
    commit(source)

    problem = "alpha is gone at the source. Take it off the list."
    assert run("--send", code=1) == f"o/one: {problem}\n"
    assert not one.pulls


def test_refuses_a_link_at_the_source(run: Send, one: FakeTarget, source: Path) -> None:
    """A link could point at anything in the other repo."""
    (source / SKILLS / "alpha/link").symlink_to("/etc/passwd")
    commit(source)

    problem = f"{SKILLS}/alpha/link isn't a plain file, so it isn't copied."
    assert run("--send", code=1) == f"o/one: {problem}\n"
    assert not one.pulls


def test_an_empty_list_needs_no_key(
    run: Send, listing: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Until a repo asks, there's nothing to do."""
    monkeypatch.delenv("GH_TOKEN")
    assert run("--send", code=1) == "No GitHub key. Set GH_TOKEN first.\n"

    listing.write_text("[]", encoding="utf-8")
    assert run("--send") == "No repo has asked for updates.\n"


def test_a_list_that_cannot_be_used_stops_everything(
    run: Send, hub: FakeHub, one: FakeTarget, listing: Path
) -> None:
    """Not one repo is asked about."""
    listing.write_text('[{"repo": "x/one", "skills": ["alpha"]}]', encoding="utf-8")

    assert run("--send", code=1).startswith("x/one isn't one of o's repos.")
    assert not hub.received
    assert not one.pulls
