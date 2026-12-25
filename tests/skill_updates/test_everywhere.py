"""One changed line at the source reaches every place that uses the skill."""

import json
from pathlib import Path

import sync_skills

from tests.skill_updates.conftest import Send
from tests.skill_updates.fake_target import SKILLS, FakeHub, FakeTarget
from tests.test_skill_bundle import commit, write

PAGE = "alpha/SKILL.md"
NEW = b"---\nname: alpha\ndescription: A test skill\n---\nOne more line.\n"


def test_one_line_reaches_the_bundle_sgsg_and_two_repos(
    run: Send, hub: FakeHub, one: FakeTarget, sgsg: Path, source: Path
) -> None:
    """Each gets the same bytes, except where a repo has an edit of its own."""
    two = hub.add("o/two", {f"{SKILLS}/{PAGE}": b"an edit of its own"})
    listed = [{"repo": name, "skills": ["alpha"]} for name in ("o/one", "o/two")]
    (hub.folder / "repos.json").write_text(json.dumps(listed), encoding="utf-8")
    write(source / SKILLS / PAGE, NEW)
    newest = commit(source)
    pin = {"source": str(source), "commit": newest}
    lock = pin | {"skills": {"alpha": {}}, "left_out": []}

    for folder in (hub.folder / "bundle", sgsg / "reference"):
        (folder / "skills").mkdir(parents=True, exist_ok=True)
        write(folder / "skills.lock.json", json.dumps(lock).encode())
        assert sync_skills.main(["--into", str(folder)]) == 0
        assert (folder / "skills" / PAGE).read_bytes() == NEW

    run("--send")
    assert one.read(one.offer()[1], f"{SKILLS}/{PAGE}") == NEW.decode().strip()
    pull, branch = two.offer()
    assert two.read(branch, f"{SKILLS}/{PAGE}") == "an edit of its own"
    assert "\n+One more line.\n" in pull["body"]
