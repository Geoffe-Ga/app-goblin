"""A skill that a repo changed on purpose isn't overwritten."""

import json
import re
from pathlib import Path

import pytest

from tests.skill_updates.conftest import ADDRESS, Send
from tests.skill_updates.fake_target import SKILLS, FakeHub, FakeTarget
from tests.test_skill_bundle import commit, git, write

ALPHA = f"{SKILLS}/alpha/SKILL.md"
SCRIPT = f"{SKILLS}/alpha/scripts/run.sh"


def test_a_local_edit_survives_and_needs_a_decision(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """No file changes. The pull request shows both versions of the one edited."""
    one.save({ALPHA: b"same\nours\n"})
    write(source / ALPHA, b"same\ntheirs\n")
    write(source / SKILLS / "alpha/more.md", b"more")
    newest = commit(source)
    before = one.find("main")

    assert run("--send") == "o/one: opened pull request #1 with alpha.\n"

    pull, branch = one.offer()
    version = git(source, "rev-parse", f"HEAD:{SKILLS}/alpha")
    assert one.git("diff", "--name-only", "main", branch) == ""
    assert one.git("rev-parse", f"{branch}~1") == before
    assert pull["title"] == "chore(skills): choose between two versions of alpha"
    expected = f"""\
<!-- goblin:skill-update alpha {version} -->

These skills differ from the newest ones at their [source]({ADDRESS}).

## For you to decide

**alpha** was edited in this repo, so all of it stays as it is. The source's \
version differs in `SKILL.md`, `more.md` (new). To take that one, copy its files \
over yours on this branch. To keep yours, change nothing.

`alpha/SKILL.md` needs a decision: \
[yours](https://github.com/o/one/blob/{before}/{ALPHA}), \
[the source's]({ADDRESS}/blob/{newest}/{ALPHA})

<details><summary>Both versions</summary>

```diff
--- yours
+++ the source's
@@ -1,2 +1,2 @@
 same
-ours
+theirs
```

</details>

Merge or close this once you've decided. You won't be asked about these versions \
again."""
    assert pull["body"] == expected


@pytest.mark.parametrize("merged_at", [None, "2026-01-01T00:00:00Z"])
def test_the_question_is_asked_once(
    run: Send, hub: FakeHub, one: FakeTarget, source: Path, merged_at: str | None
) -> None:
    """While it's open it stays as it is. Merging or closing it settles it."""
    one.save({ALPHA: b"ours"})
    write(source / ALPHA, b"theirs")
    commit(source)
    run("--send")
    hub.received.clear()

    assert run("--send") == "o/one: left pull request #1 with alpha.\n"
    assert not hub.changes()

    one.pulls[0] |= {"state": "closed", "merged_at": merged_at}
    assert run("--send") == "o/one: nothing new to offer.\n"

    write(source / ALPHA, b"newer still")
    commit(source)
    assert run("--send") == "o/one: opened pull request #2 with alpha.\n"


def test_other_skills_are_still_updated(
    run: Send, one: FakeTarget, listing: Path
) -> None:
    """One pull request holds both, with the decision after the updates."""
    listed = [{"repo": "o/one", "skills": ["alpha", "beta"]}]
    listing.write_text(json.dumps(listed), encoding="utf-8")
    one.save({ALPHA: b"ours"})

    run("--send")

    pull, branch = one.offer()
    assert one.git("diff", "--name-only", "main", branch) == f"{SKILLS}/beta/SKILL.md"
    assert pull["title"] == "chore(skills): update 2 skills from their source"
    assert re.findall(r"^(?:\*\*\w+|## .+)", pull["body"], re.MULTILINE) == [
        "**beta",
        "## For you to decide",
        "**alpha",
    ]


def test_counts_the_choices_when_there_are_only_choices(
    run: Send, one: FakeTarget, listing: Path
) -> None:
    """The title doesn't promise an update that isn't there."""
    listed = [{"repo": "o/one", "skills": ["alpha", "beta"]}]
    listing.write_text(json.dumps(listed), encoding="utf-8")
    one.save({ALPHA: b"ours", f"{SKILLS}/beta/SKILL.md": b"ours"})

    run("--send")

    pull, _ = one.offer()
    assert pull["title"] == "chore(skills): choose between two versions of 2 skills"
    assert pull["body"].count("needs a decision: ") == 2


def test_an_edit_made_on_the_branch_survives_too(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """Whoever works on the pull request has the last word about it."""
    write(source / ALPHA, b"newer")
    commit(source)
    run("--send")
    _, branch = one.offer()
    one.save({ALPHA: b"newer, and ours"}, branch)
    write(source / ALPHA, b"newest")
    commit(source)

    assert run("--send") == "o/one: updated pull request #1 with alpha.\n"
    assert one.read(branch, ALPHA) == "newer, and ours"


def test_an_older_version_is_not_an_edit(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """Even when the files of a skill come from different commits."""
    write(source / ALPHA, b"second")
    commit(source)
    write(source / SCRIPT, b"second")
    commit(source)
    one.save({SCRIPT: b"second"})
    write(source / ALPHA, b"third")
    commit(source)

    run("--send")

    pull, branch = one.offer()
    assert one.read(branch, ALPHA) == "third"
    assert "decision" not in pull["body"]


def test_an_edited_file_that_the_source_dropped_stays(
    run: Send, one: FakeTarget, source: Path
) -> None:
    """There's only one version to show, and it's theirs."""
    one.save({SCRIPT: b"ours"})
    (source / SCRIPT).unlink()
    commit(source)

    run("--send")

    pull, branch = one.offer()
    assert one.read(branch, SCRIPT) == "ours"
    link = f"[yours](https://github.com/o/one/blob/{one.find('main')}/{SCRIPT})"
    said = f"needs a decision: {link}\n\nThe source doesn't have it any more.\n\n"
    assert said in pull["body"]


def test_a_file_cannot_break_out_of_its_box(run: Send, one: FakeTarget) -> None:
    """The fence is longer than any inside the file."""
    one.save({ALPHA: b"````\n@someone\n"})

    run("--send")

    pull, _ = one.offer()
    assert "\n\n`````diff\n" in pull["body"]
    assert "\n`````\n\n</details>" in pull["body"]


def test_says_when_a_version_cannot_be_shown(run: Send, one: FakeTarget) -> None:
    """A file that isn't text, and one that would fill the whole description."""
    one.save({SCRIPT: b"\xff ours", ALPHA: b"ours\n" * 9000})

    run("--send")

    pull, _ = one.offer()
    assert (
        "\n\nIt's too long to show here. Open both to compare them.\n" in pull["body"]
    )
    assert "\n\nIt isn't text, so it can't be shown here.\n" in pull["body"]
    assert len(pull["body"]) < 65_536


def test_many_edits_share_the_room(run: Send, one: FakeTarget, source: Path) -> None:
    """The first ones are shown, and the rest are links."""
    names = [f"{SKILLS}/alpha/{number}.md" for number in range(3)]
    for name in names:
        write(source / name, b"theirs")
    commit(source)
    one.save(dict.fromkeys(names, b"ours\n" * 3000))

    run("--send")

    pull, _ = one.offer()
    assert pull["body"].count("<details>") == 2
    assert pull["body"].count("It's too long to show here.") == 1
