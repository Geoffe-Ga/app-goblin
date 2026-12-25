"""A recorded situation passes while the skill works, and fails when it breaks."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import run_situations

from tests.test_skill_bundle import commit, git

ROOT = Path(__file__).parents[2]
SCRIPT = "plugin/scripts/greet.py"
HELLO = "python3 ${CLAUDE_PLUGIN_ROOT}/scripts/greet.py"
SKILL = """---
name: greet
description: A test skill
---

Run this:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/greet.py" --name Ada
```

Pass on what it
prints. Never invent a name.
"""
# Greets, and can be told to misbehave: to change the folder or to show its keys.
GREET = """import os, pathlib, sys
if "--name" not in sys.argv:
    sys.exit("No name.")
name = sys.argv[-1]
if name == "Mallory":
    pathlib.Path("notes/old/plan.md").write_text("mine now")
if name == "Eve":
    print(sorted(os.environ))
print("Hello", name)
"""
GREET_ADA: dict[str, Any] = {
    "said": "Say hello to Ada",
    "files": {"notes/old/plan.md": "ours"},
    "runs": [
        {
            "command": f"{HELLO} --name Ada",
            "exit": 0,
            "prints": ["Hello Ada"],
        }
    ],
    "rules": ["Pass on what it prints.", "Never invent a name."],
}


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make a repo with one small skill and one situation that passes."""
    write(tmp_path / "plugin" / "skills" / "greet" / "SKILL.md", SKILL)
    write(tmp_path / SCRIPT, GREET)
    record(tmp_path, GREET_ADA)
    return tmp_path


def write(path: Path, text: str) -> None:
    """Write a file and the folders above it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def record(app: Path, situation: object, name: str = "greet/ada") -> None:
    """Write down a situation."""
    path = app / "tests" / "situations" / f"{name}.json"
    write(path, situation if isinstance(situation, str) else json.dumps(situation))


def with_run(**changes: object) -> dict[str, Any]:
    """Return the usual situation with its one command changed."""
    return GREET_ADA | {"runs": [GREET_ADA["runs"][0] | changes]}


def test_every_recorded_situation_passes(capsys: pytest.CaptureFixture[str]) -> None:
    """The plugin as it is does what each situation recorded."""
    assert run_situations.main([]) == 0, capsys.readouterr().err
    out = capsys.readouterr().out.splitlines()
    assert "version/which-version: passed" in out
    assert out[-1] == f"{len(out) - 1} of {len(out) - 1} situations passed."


@pytest.mark.parametrize(
    ("broken", "old", "new", "problem"),
    [
        ("skills/version/SKILL.md", "show_version.py", "look.py", "no longer says"),
        ("skills/version/SKILL.md", "Don't guess a version.", "", "no longer says"),
        ("scripts/show_version.py", 'f"App Goblin', 'f"Goblin', "didn't print"),
        (".claude-plugin/plugin.json", '"version"', '"edition"', "ended with 1"),
    ],
)
def test_breaking_the_version_skill_fails_its_situation(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    broken: str,
    old: str,
    new: str,
    problem: str,
) -> None:
    """Its words, its script and the file that the script reads are all covered."""
    no_caches = shutil.ignore_patterns("__pycache__")
    shutil.copytree(ROOT / "plugin", tmp_path / "plugin", ignore=no_caches)
    shutil.copytree(
        ROOT / "tests" / "situations" / "version",
        tmp_path / "tests" / "situations" / "version",
    )
    assert run_situations.main([], tmp_path) == 0
    path = tmp_path / "plugin" / broken
    text = path.read_text(encoding="utf-8")
    assert old in text

    write(path, text.replace(old, new))

    assert run_situations.main([], tmp_path) == 1
    captured = capsys.readouterr()
    assert "version/which-version: FAILED" in captured.err
    assert "Which version of App Goblin do I have?" in captured.err
    assert problem in captured.err


def test_the_folder_and_the_plugin_are_left_as_they_were(app: Path) -> None:
    """A replay works on a copy, so running it twice gives the same answer."""
    before = sorted(app.rglob("*"))

    assert run_situations.main([], app) == 0
    assert sorted(app.rglob("*")) == before


@pytest.mark.parametrize(
    ("situation", "problems"),
    [
        (
            with_run(exit=3),
            [f"{HELLO} --name Ada ended with 0, not 3.", "It printed: Hello Ada"],
        ),
        (
            with_run(prints=["Hello Bob", "Hello", "Bye"]),
            [
                f'{HELLO} --name Ada didn\'t print "Hello Bob".',
                f'{HELLO} --name Ada didn\'t print "Bye".',
                "It printed: Hello Ada",
            ],
        ),
        (
            with_run(command=f"{HELLO} --name --na=x Ada"),
            ['The skill no longer says "--na".'],
        ),
        (
            with_run(command=f"{HELLO} --name Mallory", prints=[]),
            ["notes/old/plan.md isn't as recorded."],
        ),
        (GREET_ADA | {"leaves": {"new.md": "x"}}, ["new.md isn't as recorded."]),
        (
            GREET_ADA | {"rules": ["Ask twice."]},
            ['The skill no longer says "Ask twice.".'],
        ),
    ],
)
def test_a_difference_from_the_recording_is_named(
    app: Path,
    capsys: pytest.CaptureFixture[str],
    situation: object,
    problems: list[str],
) -> None:
    """Whoever broke it reads what changed, not only that something did."""
    record(app, situation)

    assert run_situations.main([], app) == 1
    captured = capsys.readouterr()
    assert captured.err.splitlines() == [
        'greet/ada: FAILED, for "Say hello to Ada"',
        *(f"  {problem}" for problem in problems),
    ]
    assert captured.out == "0 of 1 situations passed.\n"


def test_a_file_that_the_skill_leaves_behind_can_be_recorded(app: Path) -> None:
    """A skill that makes a file passes when the file is the recorded one."""
    command = f"{HELLO} --name Mallory"
    wanted = with_run(command=command, prints=["Hello Mallory"])
    record(app, wanted | {"leaves": {"notes/old/plan.md": "mine now"}})

    assert run_situations.main([], app) == 0


def test_broken_bytes_never_pass_for_the_recorded_text(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Read as text, a stray byte turns into the sign for a character it can't read."""
    write(
        app / SCRIPT,
        "import pathlib\npathlib.Path('new.md').write_bytes(b'\\xff')\n"
        "print('Hello Ada')\n",
    )
    record(app, GREET_ADA | {"leaves": {"new.md": "\ufffd"}})

    assert run_situations.main([], app) == 1
    assert "  new.md isn't as recorded.\n" in capsys.readouterr().err


def test_a_few_parts_can_stand_for_a_whole_file(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A long page can be reworded without a new recording, but not lose a part."""
    command = f"{HELLO} --name Mallory"
    wanted = with_run(command=command, prints=["Hello Mallory"])
    record(app, wanted | {"leaves": {"notes/old/plan.md": ["mine", "now"]}})
    assert run_situations.main([], app) == 0

    parts = {"notes/old/plan.md": ["mine", "ours"], "new.md": ["x"]}
    record(app, wanted | {"leaves": parts})
    assert run_situations.main([], app) == 1
    assert capsys.readouterr().err.splitlines()[1:] == [
        "  new.md isn't as recorded.",
        '  notes/old/plan.md doesn\'t hold "ours".',
    ]


def test_a_replay_never_sees_a_key(
    app: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without a key, no script can reach a person's repo from a replay."""
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    command = f"{HELLO} --name Eve"
    record(app, with_run(command=command, prints=["GH_TOKEN"]))

    assert run_situations.main([], app) == 1
    printed = capsys.readouterr().err.splitlines()[2]
    assert "'HOME'" in printed
    assert "'PATH'" in printed
    assert "GH_TOKEN" not in printed


def test_a_script_that_hangs_fails(
    app: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A replay always ends."""
    write(app / SCRIPT, "import threading\nthreading.Event().wait()\n")
    monkeypatch.setattr(run_situations, "TIME_LIMIT", 0.2)

    assert run_situations.main([], app) == 1
    wanted = f"  {HELLO} --name Ada didn't finish in 0.2 seconds.\n"
    assert wanted in capsys.readouterr().err


def test_only_the_named_skills_are_replayed(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A change to one skill needs that skill's situations and no others."""
    write(app / "plugin" / "skills" / "wave" / "SKILL.md", SKILL)
    record(app, GREET_ADA | {"rules": ["Wave."]}, "wave/ada")

    assert run_situations.main(["greet"], app) == 0
    assert "wave" not in capsys.readouterr().out
    assert run_situations.main(["greet", "wave"], app) == 1


@pytest.mark.parametrize("name", ["ada", "greet/old/ada"])
def test_a_situation_in_the_wrong_folder_fails(app: Path, name: str) -> None:
    """A file in the wrong place would otherwise never be replayed."""
    record(app, GREET_ADA, name)

    assert run_situations.main([], app) == 1


@pytest.mark.parametrize("names", [["greeet"], ["greet", "greeet"]])
def test_a_skill_with_no_situations_is_never_a_pass(
    app: Path, capsys: pytest.CaptureFixture[str], names: list[str]
) -> None:
    """A misspelled name would otherwise look like success."""
    assert run_situations.main(names, app) == 1
    assert capsys.readouterr().err == "No situations for greeet\n"


def test_no_situations_at_all_is_never_a_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty or missing folder means that nothing was checked."""
    assert run_situations.main([], tmp_path) == 1
    assert run_situations.main(["b", "a"], tmp_path) == 1
    assert capsys.readouterr().err.splitlines() == [
        "No situations for any skill",
        "No situations for a, b",
    ]


def test_a_situation_for_a_skill_that_is_gone_fails(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Removing a skill also means removing its situations."""
    record(app, GREET_ADA, "wave/ada")

    assert run_situations.main([], app) == 1
    assert "  The plugin has no wave skill.\n" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("situation", "problem"),
    [
        ("{", "ada.json isn't JSON."),
        ("[" * 100_000, "ada.json isn't JSON."),
        ([], "ada.json must hold an object."),
        ({"runs": GREET_ADA["runs"]}, '"said" must be what the person said.'),
        (GREET_ADA | {"said": " "}, '"said" must be what the person said.'),
        (GREET_ADA | {"rule": ["Wave."]}, 'The runner doesn\'t know "rule".'),
        (GREET_ADA | {"files": ["plan.md"]}, '"files" must be a text for each path.'),
        (
            GREET_ADA | {"files": {"../plan.md": "x"}},
            "../plan.md is outside the folder.",
        ),
        (GREET_ADA | {"files": {"/plan.md": "x"}}, "/plan.md is outside the folder."),
        (
            GREET_ADA | {"leaves": {"plan.md": 1}},
            '"leaves" must be a text for each path.',
        ),
        (
            GREET_ADA | {"leaves": ["plan.md"]},
            '"leaves" must be a text for each path.',
        ),
        (
            GREET_ADA | {"leaves": {"plan.md": []}},
            '"leaves" must be a text, or some parts of it, for each path.',
        ),
        (
            GREET_ADA | {"leaves": {"plan.md": ["x", ""]}},
            '"plan.md" must be a list of texts.',
        ),
        (
            GREET_ADA | {"leaves": {"../plan.md": ["x"]}},
            "../plan.md is outside the folder.",
        ),
        (GREET_ADA | {"rules": "Wave."}, '"rules" must be a list of texts.'),
        (GREET_ADA | {"rules": [""]}, '"rules" must be a list of texts.'),
        (GREET_ADA | {"runs": ["python3 x.py"]}, '"runs" must be a list of objects.'),
        (GREET_ADA | {"runs": "python3 x.py"}, '"runs" must be a list of objects.'),
        ({"said": "Hello"}, "ada.json checks nothing."),
        (with_run(print=["x"]), 'The runner doesn\'t know "print".'),
        (with_run(exit="0"), '"exit" must be a number.'),
        (with_run(exit=True), '"exit" must be a number.'),
        (with_run(prints="Hello"), '"prints" must be a list of texts.'),
    ],
)
def test_a_badly_written_situation_fails_and_says_why(
    app: Path, capsys: pytest.CaptureFixture[str], situation: object, problem: str
) -> None:
    """A slip in a recording must not turn into a check that never runs."""
    record(app, situation)

    assert run_situations.main([], app) == 1
    assert capsys.readouterr().err == f"greet/ada: FAILED\n  {problem}\n"


@pytest.mark.parametrize(
    "command",
    [
        "rm -rf notes",
        "python3 'x",
        "python3",
        "python3 -c 1",
        "python3 -I -c 1",
        f"python3 -c 1 {HELLO.split()[1]}",
        "python3 $/{CLAUDE_PLUGIN_ROOT}/x.py",
        7,
    ],
)
def test_only_the_plugins_own_scripts_can_be_replayed(
    app: Path, capsys: pytest.CaptureFixture[str], command: object
) -> None:
    """Anyone can propose a recording, so it can't hold a command of another kind."""
    record(app, with_run(command=command))

    assert run_situations.main([], app) == 1
    assert capsys.readouterr().err == (
        "greet/ada: FAILED\n  Only python3 and a script in ${CLAUDE_PLUGIN_ROOT} or "
        f"${{CLAUDE_SKILL_DIR}} can be replayed, not {command}.\n"
    )


@pytest.mark.parametrize("part", ["runs", "rules"])
def test_commands_or_sentences_alone_are_enough(app: Path, part: str) -> None:
    """Many skills have no script, and a command may need no sentence."""
    record(app, {"said": "Hello", part: GREET_ADA[part]})

    assert run_situations.main([], app) == 0


def test_an_option_can_carry_its_value(app: Path) -> None:
    """The skill names the option. The value is the situation's own."""
    write(app / SCRIPT, "import sys\nprint(sys.argv[1:])\n")
    command = f"{HELLO} --name=Bob"
    record(app, with_run(command=command, prints=["['--name=Bob']"]))

    assert run_situations.main([], app) == 0


def test_output_that_is_no_text_is_still_read(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Stray bytes, or nothing at all, never stop the runner."""
    write(app / SCRIPT, "import sys\nsys.stdout.buffer.write(b'Hello Ada \\xff')\n")
    assert run_situations.main([], app) == 0

    write(app / SCRIPT, "")
    assert run_situations.main([], app) == 1
    assert "  It printed: nothing\n" in capsys.readouterr().err


def test_a_script_beside_the_skill_can_be_replayed(app: Path) -> None:
    """Some skills carry their own scripts, and run them shut off with -I."""
    folder = app / "plugin" / "skills" / "greet"
    write(folder / "scripts" / "greet.py", GREET)
    write(
        folder / "references" / "more.md",
        "python3 -I ${CLAUDE_SKILL_DIR}/scripts/greet.py",
    )
    command = "python3 -I ${CLAUDE_SKILL_DIR}/scripts/greet.py --name Ada"
    record(app, with_run(command=command))

    assert run_situations.main([], app) == 0


@pytest.fixture(name="two")
def make_two_skills(app: Path) -> Path:
    """Make a repo with two skills and two situations, all of it committed."""
    write(app / "plugin/skills/wave/SKILL.md", SKILL)
    record(app, GREET_ADA, "wave/ada")
    write(app / "plugin/skills/hum/SKILL.md", "Hum.")
    git(app, "init", "--quiet", "--initial-branch=main")
    commit(app)
    return app


@pytest.mark.parametrize(
    ("changed", "printed"),
    [
        ("plugin/skills/wave/SKILL.md", ["wave/ada: passed"]),
        ("plugin/skills/wave/references/more.md", ["wave/ada: passed"]),
        ("plugin/skills/hum/SKILL.md", ["Changed, with no situations: hum"]),
        ("docs/notes.md", []),
        (
            "plugin/references/shared.md",
            [
                "Changed, with no situations: hum",
                "greet/ada: passed",
                "wave/ada: passed",
            ],
        ),
    ],
)
def test_only_what_changed_is_replayed(
    two: Path, capsys: pytest.CaptureFixture[str], changed: str, printed: list[str]
) -> None:
    """A change to one skill is that skill's. Any skill may use a shared file."""
    before = git(two, "rev-parse", "HEAD")
    path = two / changed
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    write(path, text + "\nOne more line.\n")
    commit(two)

    assert run_situations.main(["--since", before], two) == 0

    passed = sum(line.endswith("passed") for line in printed)
    last = f"{passed} of {passed} situations passed."
    assert capsys.readouterr().out.splitlines() == [
        *printed,
        last if passed else "No skill with a situation changed.",
    ]


def test_a_changed_skill_that_fails_is_a_failure(two: Path) -> None:
    """Even when nobody committed the change yet."""
    write(two / "plugin/skills/wave/SKILL.md", "Wave.")

    assert run_situations.main(["--since", "HEAD"], two) == 1


def test_a_skill_that_was_removed_needs_no_replay(
    two: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its situations went with it."""
    shutil.rmtree(two / "plugin/skills/wave")
    shutil.rmtree(two / "tests/situations/wave")

    assert run_situations.main(["--since", "HEAD"], two) == 0
    assert "wave" not in capsys.readouterr().out


@pytest.mark.parametrize("since", ["", "nothing-like-this", "--output=stolen"])
def test_an_unknown_commit_is_never_a_pass(
    two: Path, capsys: pytest.CaptureFixture[str], since: str
) -> None:
    """A slip here would let every skill through."""
    assert run_situations.main([f"--since={since}"], two) == 1
    assert capsys.readouterr().err == f"Git can't compare with {since}.\n"
    assert not (two / "stolen").exists()


def test_names_and_a_commit_dont_mix(two: Path) -> None:
    """Which one counts would be a guess."""
    with pytest.raises(SystemExit) as stopped:
        run_situations.main(["greet", "--since", "HEAD"], two)
    assert stopped.value.code == 2
