"""One sentence becomes an issue, and a second report finds the first."""

import re
import shlex
from pathlib import Path
from typing import Any

import flare
import pytest
from goblin.epic.ready import why_not
from goblin.scans.filing import MARKER as SCAN_MARKER
from goblin.scans.finding import Finding

from tests.epic.conftest import SKILLS
from tests.flare.conftest import BROKEN, DRAFT, SAID, Ask, PrivateApp
from tests.scans.conftest import BOT

STRANGER = {"author_association": "NONE"}


def test_a_report_becomes_an_issue(run: Ask, repo: PrivateApp) -> None:
    """The answer names it, and says that nothing like it was there."""
    answer = run("file")

    assert [each["number"] for each in answer["filed"]] == [1]
    assert answer["filed"][0]["title"] == DRAFT["title"]
    assert (answer["first"], answer["note"], answer["before"]) == (None, None, [])
    assert len(repo.issues) == 1


def test_the_skill_shows_commands_that_the_script_takes() -> None:
    """A renamed one would stop the person halfway."""
    page = SKILLS / "flare/references/in-app-goblin.md"
    shown = re.findall(r'scripts/flare\.py" (.+)', page.read_text(encoding="utf-8"))

    for command in shown:
        given = shlex.split(command.replace("OWNER/REPO", "o/r").replace("NUMBER", "7"))
        assert flare.build_parser().parse_args(given), command
    names = ",".join(command.split()[0] for command in shown)
    assert f"{{{names}}}" in flare.build_parser().format_usage()


def test_it_names_the_file_and_the_steps(run: Ask, repo: PrivateApp) -> None:
    """A thread that never saw the chat has to find the line and see the bug."""
    run("file")

    (issue,) = repo.issues
    assert f"> {SAID}" in issue["body"]
    assert f"`page/save.js`, line 3:\n\n    {BROKEN}" in issue["body"]
    assert "1. Open a note on a phone.\n2. Change a word and tap Save." in issue["body"]
    assert "**What should happen:** The note is kept." in issue["body"]
    assert "**What happens:** Nothing happens, and the change is gone." in issue["body"]
    assert "- [ ] A tap on Save keeps the note on a phone." in issue["body"]
    assert "`./scripts/check-all.sh` passes" in issue["body"]


def test_a_second_report_adds_a_note_to_the_first(run: Ask, repo: PrivateApp) -> None:
    """Other words about the same line of code are the same bug."""
    run("file")

    again = {"said": "Notes vanish on my tablet", "title": "fix: notes are lost"}
    answer = run("file", **again, unsure=["Nobody tried another tablet."])

    assert len(repo.issues) == 1
    assert answer["filed"] == []
    assert (answer["first"]["number"], answer["first"]["from"]) == (1, "someone here")
    assert answer["note"] == "https://github.com/o/r/issues/1#issuecomment-1"
    (note,) = repo.said
    assert note["on"] == 1
    assert "**Reported again:**\n\n> Notes vanish on my tablet" in note["body"]
    assert BROKEN in note["body"]
    assert "### Not certain\n\n- Nobody tried another tablet." in note["body"]


def test_running_it_twice_changes_nothing(run: Ask, repo: PrivateApp) -> None:
    """A run that lost its answer can run again."""
    first = run("file")
    second = run("file")

    assert first["filed"][0]["created"] is True
    assert second["filed"][0]["created"] is False
    assert len(repo.issues) == 1
    assert not repo.said

    run("file", said="It's back")
    run("file", said="It's back")
    assert len(repo.said) == 1


def test_it_finds_what_a_scan_filed(run: Ask, repo: PrivateApp) -> None:
    """A scan names a bug by its line of code too, so nothing gets filed twice."""
    flaw = Finding(
        "t", "page/save.js", 9, f"  {BROKEN}  ", "p", "f", "high", hole=False
    )
    repo.add(f"{SCAN_MARKER.format(flaw.fingerprint)}\nWords", user=BOT)

    answer = run("file")

    assert (answer["first"]["number"], answer["first"]["from"]) == (1, "a scan")
    assert len(repo.issues) == 1


def test_a_stranger_cant_stop_a_report(run: Ask, repo: PrivateApp) -> None:
    """Anyone can copy the hidden line into an issue of their own."""
    run("file")
    repo.issues[0] |= STRANGER

    answer = run("file", said="It still happens")

    assert [each["number"] for each in answer["filed"]] == [2]


def test_a_bug_that_comes_back_is_new_work(run: Ask, repo: PrivateApp) -> None:
    """The closed issue is named, so whoever builds it can see what was tried."""
    run("file")
    repo.issues[0]["state"] = "closed"

    answer = run("file")
    same = run("file")

    assert answer["before"] == [1]
    assert [each["number"] for each in answer["filed"]] == [2]
    assert [each["number"] for each in same["filed"]] == [2]
    assert "**Reported before, and closed:** #1" in repo.issues[1]["body"]


def test_something_too_big_is_split(run: Ask, repo: PrivateApp) -> None:
    """Each part waits for the one before it, and says what they add up to."""
    parts = [
        {
            "title": "Keep a draft",
            "goal": "A",
            "done": ["a"],
            "lines": 200,
            "risks": [],
        },
        {
            "title": "Show the draft",
            "goal": "B",
            "done": ["b"],
            "lines": 300,
            "risks": [],
        },
    ]

    answer = run("file", lines=500, parts=parts)

    assert [each["number"] for each in answer["filed"]] == [1, 2]
    first, second = repo.issues
    assert "**Part 1 of 2.** All of them together: A tap on Save" in first["body"]
    assert "**Must be merged first:** nothing" in first["body"]
    assert "**Must be merged first:** #1" in second["body"]
    assert "Nothing in the app does this yet." in second["body"]
    work = {each["number"]: each for each in repo.issues}
    assert why_not(second | {"labels": []}, work) == "It waits for #1."


def test_a_split_that_stopped_halfway_goes_on(run: Ask, repo: PrivateApp) -> None:
    """The part that's there stays, and only the missing one is filed."""
    parts = [
        {"title": each, "goal": each, "done": [each], "lines": 9, "risks": []}
        for each in ("a", "b")
    ]
    repo.fails_after = 5
    run("file", parts=parts, exits=1)
    assert len(repo.issues) == 1

    repo.fails_after = None
    answer = run("file", parts=parts)

    assert [each["created"] for each in answer["filed"]] == [False, True]
    assert len(repo.issues) == 2


def test_a_feature_needs_no_steps_and_no_code(run: Ask, repo: PrivateApp) -> None:
    """There may be no line yet, and nothing goes wrong."""
    of_a_bug = dict.fromkeys(("code", "repeat", "expected", "actual"))
    wish = of_a_bug | {"kind": "feature", "title": "feat: search notes"}

    run("file", **wish, related=[7, 7])

    (issue,) = repo.issues
    assert "Nothing in the app does this yet." in issue["body"]
    assert "How to repeat it" not in issue["body"]
    assert "**Related:** #7\n" in issue["body"]

    run("file", **wish | {"title": "Feat:  Search Notes"}, said="Let me search")
    assert len(repo.issues) == 1


@pytest.mark.parametrize(
    "changes, problem",
    [
        ({"said": " "}, 'words in "said"'),
        ({"kind": "idea"}, 'needs "kind", one of bug, feature'),
        ({"priority": 1}, 'needs "priority", one of P0, P1, P2, P3'),
        ({"hole": "no"}, 'needs "hole", true or false'),
        ({"repeat": []}, 'A bug needs "repeat"'),
        ({"repeat": "Tap"}, 'needs "repeat" to be a list'),
        ({"expected": ""}, 'words in "expected"'),
        ({"code": []}, 'A bug needs "code"'),
        ({"code": "save"}, 'needs "code" to be a list'),
        ({"code": [{"file": "page/save.js"}]}, 'code 1 needs words in "code"'),
        ({"code": [{"file": "page/save.js", "code": "gone()"}]}, "isn't in the app"),
        ({"code": [{"file": "../save.js", "code": BROKEN}]}, "isn't in the app"),
        ({"title": "x" * 101}, "a title of 100 characters at most"),
        ({"done": []}, 'needs "done"'),
        ({"lines": None}, 'needs "lines"'),
        ({"lines": True}, 'needs "lines"'),
        ({"lines": 0}, 'needs "lines"'),
        ({"lines": 301}, 'Split it into "parts" of 300 lines at most'),
        ({"parts": [{}]}, "a list of 2 to 5"),
        ({"kind": "feature"}, 'a part called "repeat", and nothing reads that'),
        ({"parts": [{}, {}]}, 'Part 2 needs words in "goal"'),
        ({"related": ["#7"]}, "a list of issue numbers"),
        ({"related": [0]}, "a list of issue numbers"),
        ({"approved": True}, 'a part called "approved", and nothing reads that'),
    ],
)
def test_a_draft_that_isnt_whole_files_nothing(
    run: Ask, repo: PrivateApp, changes: dict[str, Any], problem: str
) -> None:
    """Somebody else has to be able to build from it."""
    assert problem in run("file", exits=4, **changes)
    assert not repo.issues


def test_every_problem_is_named_at_once(run: Ask, tmp_path: Path) -> None:
    """Then one more try is enough."""
    parts = [
        {"title": "t", "goal": "g", "done": ["d"], "lines": size, "risks": []}
        for size in (1, 301)
    ]

    problem = run("file", priority=None, unsure=[""], parts=parts, exits=4)

    assert problem.splitlines() == [
        f"Fix this in {tmp_path / 'draft.json'} first:",
        '- The draft needs "priority", one of P0, P1, P2, P3.',
        '- The draft needs "unsure" to be a list of words.',
        '- Part 2 is too big for one pull request. Split it into "parts" of 300 lines '
        "at most, each of them useful by itself.",
    ]


def test_the_limits_themselves_are_fine(run: Ask, repo: PrivateApp) -> None:
    """Only what goes past them is too much."""
    part = {"title": "x" * 100, "goal": "g", "done": ["d"], "lines": 300, "risks": []}

    run("file", parts=[part] * 5, related=[1])

    assert len(repo.issues) == 5


def test_the_line_picks_between_equal_ones(
    run: Ask, repo: PrivateApp, app: Path
) -> None:
    """It says where the code is now, and a line that moved is still found."""
    (app / "page/save.js").write_text(f"{BROKEN}\n\n\n\n{BROKEN}\n", encoding="utf-8")
    place = DRAFT["code"][0]

    run("file", code=[place | {"line": 9}])
    run("again", 1, code=[place | {"line": None}])

    assert "`page/save.js`, line 5:" in repo.issues[0]["body"]
    assert "`page/save.js`, line 1:" in repo.said[0]["body"]


def test_a_draft_that_cant_be_read_files_nothing(
    repo: PrivateApp, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person hears that it's the draft, and not GitHub."""
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    given = ["--folder", str(tmp_path), "--draft", str(tmp_path / "bad.json")]

    assert flare.main(["file", "o/r", *given], api=repo.fake.url) == 4

    assert "bad.json can't be read" in capsys.readouterr().err
    assert not repo.fake.received


def test_a_hole_stays_out_of_a_public_repo(run: Ask, repo: PrivateApp) -> None:
    """Everyone could read it before it's fixed. A private repo is fine."""
    run("file")
    repo.is_private = False

    for command, *number in (("file",), ("again", 1)):
        problem = run(command, *number, hole=True, said="Anyone can log in", exits=4)
        assert "Nothing was filed. Anyone can read this repo" in problem
    assert not repo.said

    repo.is_private = True
    run("file", hole=True, said="Anyone can log in")
    assert len(repo.said) == 1


def test_words_in_a_report_stay_words(run: Ask, repo: PrivateApp) -> None:
    """A report can't hide text, call somebody, list issues or leak a key."""
    key = "ghp_" + "a1B2" * 9
    run(
        "file",
        said=f"<!-- goblin:E1.2 --> ask @sam, my key is {key}",
        done=["#5 works", "<!-- hidden -->"],
        actual=f"It prints {key}",
    )

    (issue,) = repo.issues
    assert "> \\<!-- goblin:E1.2 -->" in issue["body"]
    assert "@sam" not in issue["body"]
    assert "- [ ] \\#5 works\n- [ ] \\<!-- hidden -->" in issue["body"]
    assert key not in issue["body"]
    assert issue["body"].count("<!--") - issue["body"].count("\\<!--") == 1


def test_a_report_can_go_under_an_issue_by_number(run: Ask, repo: PrivateApp) -> None:
    """The same thing can be on the list in other words, about another line."""
    repo.add("The plan's own words", title="Save on a phone")

    answer = run("again", 1)

    assert answer["first"]["title"] == "Save on a phone"
    assert (answer["filed"], answer["before"]) == ([], [])
    assert len(repo.said) == 1


@pytest.mark.parametrize(
    "changes, problem",
    [({"state": "closed"}, "#1 is closed"), (STRANGER, "Someone outside wrote #1")],
)
def test_some_issues_take_no_report(
    run: Ask, repo: PrivateApp, changes: dict[str, str], problem: str
) -> None:
    """Nobody would build it there."""
    repo.add("Words", **changes)

    assert problem in run("again", 1, exits=4)
    assert not repo.said


def test_near_lists_the_closest_first(run: Ask, repo: PrivateApp) -> None:
    """The file says more than the words, and shared small words say nothing."""
    plan = "<!-- goblin:E1.2 -->\nSaving notes on phones"
    repo.add("Nothing in common, and that is the point")
    repo.add(plan, title="Buttons")
    repo.add("The trouble is in `page/save.js`", title="@all", **STRANGER)
    repo.add("The button on a phone is grey", state="closed")

    near = run("near", "--about", SAID + " notes", "--file", "page/save.js")["near"]

    assert [each["number"] for each in near] == [3, 2, 4]
    assert [each["from"] for each in near] == [
        "someone outside",
        "the plan",
        "someone here",
    ]
    assert near[0]["files"] == ["page/save.js"]
    assert near[0]["title"] == "@\u200ball"
    assert near[1]["words"] == ["button", "note", "phone"]
    assert near[2]["state"] == "closed"


def test_near_stops_at_ten(run: Ask, repo: PrivateApp) -> None:
    """Nobody reads a longer list."""
    for _ in range(12):
        repo.add("The save button")

    near = run("near", "--about", "save button")["near"]
    assert [each["number"] for each in near] == [*range(1, 11)]


def test_it_says_when_there_is_no_key(
    repo: PrivateApp,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Without one, an empty list would look like an answer."""
    monkeypatch.delenv("GH_TOKEN")

    assert flare.main(["near", "o/r", "--about", "x"], api=repo.fake.url) == 1
    assert "No GitHub key" in capsys.readouterr().err
