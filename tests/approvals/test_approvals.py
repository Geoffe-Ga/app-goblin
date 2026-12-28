"""A yes counts for the version the person saw, and for nothing else."""

import json
from pathlib import Path

import pytest
from goblin.approvals.store import COVERS

from tests.approvals.apps import (
    HELD,
    IN_CHAT,
    MESSAGE,
    approve,
    planning,
    refused,
    run,
    save,
    saved,
)


@pytest.mark.parametrize("step", COVERS)
def test_a_yes_counts_while_nothing_changes(
    app: Path, capsys: pytest.CaptureFixture[str], step: str
) -> None:
    """The person said yes to these files, and they're still the same."""
    approve(app, step, "EPIC.md")
    capsys.readouterr()

    assert run(app, "check", step, *HELD) == 0

    answer = capsys.readouterr().out
    files = ", ".join(sorted({*COVERS[step], "EPIC.md"}))
    assert answer == f"The {step} yes covers this version of {files}.\n"


def test_editing_one_word_of_the_spec_asks_again(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person said yes to a haircut."""
    approve(app, "scope")
    spec = planning(app) / "SPEC.md"
    spec.write_text(spec.read_text().replace("haircut", "massage"))
    capsys.readouterr()

    assert run(app, "check", "scope", *HELD) == 1

    assert refused(capsys) == (
        "SPEC.md changed after the scope yes. Show what changed and ask again.\n"
    )


def test_a_file_that_is_gone_counts_as_changed(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every file that differs is named."""
    approve(app, "scope")
    (planning(app) / "SCOPE.md").unlink()
    (planning(app) / "SPEC.md").write_text("")
    capsys.readouterr()

    assert run(app, "check", "scope", *HELD) == 1
    assert "SCOPE.md and SPEC.md changed after" in refused(capsys)


def test_a_new_yes_covers_the_new_version(app: Path) -> None:
    """It takes the place of the old one."""
    approve(app, "design")
    (planning(app) / "DESIGN.md").write_text("Green, not blue.")
    assert run(app, "check", "design", *HELD) == 1

    approve(app, "design")

    assert run(app, "check", "design", *HELD) == 0


def test_a_change_after_it_was_shown_gets_no_yes(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The yes was to the version on their screen."""
    assert run(app, "ask", "interview") == 0
    (planning(app) / "IDEA.md").write_text("Another idea.")
    capsys.readouterr()

    assert run(app, "record", "interview", *IN_CHAT) == 1

    assert refused(capsys) == (
        "IDEA.md changed after it was shown. Show it and ask again.\n"
    )
    assert run(app, "check", "interview", *HELD) == 1


def test_one_showing_gives_one_yes(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A later message needs to have been shown something too."""
    assert run(app, "record", "decisions", *IN_CHAT) == 1
    assert "Nothing was shown for the decisions yes" in refused(capsys)

    approve(app, "decisions")

    assert run(app, "record", "decisions", *IN_CHAT) == 1


def test_the_goblins_own_choices_go_in_the_message(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The sheet has no card for them, and the yes to it covers them too."""
    assert run(app, "ask", "decisions") == 0
    assert "you made by yourself" not in capsys.readouterr().out
    own = {
        "id": "hosting",
        "title": "Where it runs",
        "choice": "Railway.",
        "reason": "It runs the app and its database.",
        "change": "Say where.",
        "matters_for": [],
        "ask_again": {},
    }
    (planning(app) / "defaults.json").write_text(json.dumps([own]))

    assert run(app, "ask", "decisions") == 0

    said = capsys.readouterr().out
    assert "covers the choices you made by yourself too" in said
    assert said.endswith(
        "\n- Where it runs: Railway. It runs the app and its database.\n"
    )
    assert run(app, "ask", "scope") == 0
    assert "Railway" not in capsys.readouterr().out
    (planning(app) / "defaults.json").write_text("[1]")
    assert run(app, "ask", "decisions") == 1
    assert "defaults.json can't be read" in refused(capsys)


def test_a_page_that_could_not_be_shown_whole_waits_for_no_yes(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A yes would cover choices that nobody saw."""
    (planning(app) / "defaults.json").write_text("[1]")
    assert run(app, "ask", "decisions") == 1
    capsys.readouterr()

    assert run(app, "record", "decisions", *IN_CHAT) == 1

    assert "Nothing was shown for the decisions yes" in refused(capsys)


def test_a_yes_for_one_step_is_not_a_yes_for_another(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Agreeing to the idea doesn't settle the scope."""
    approve(app, "interview")
    capsys.readouterr()

    assert run(app, "check", "scope", *HELD) == 1
    assert refused(capsys) == "No scope yes is recorded. Show it and ask.\n"


def test_a_yes_does_not_stretch_to_another_file(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A step with no file of its own says which one it needs."""
    approve(app, "epic", "EPIC.md")
    capsys.readouterr()

    assert run(app, "check", "epic", *HELD, "--file", "EPIC.md") == 0
    capsys.readouterr()
    assert run(app, "check", "epic", *HELD, "--file", "SPEC.md") == 1
    assert "The epic yes didn't cover SPEC.md." in refused(capsys)


def test_the_record_holds_a_pointer_and_nothing_else(app: Path) -> None:
    """The repo can be public, so nothing the person wrote is kept."""
    save(app, {"step": "Scope"})

    approve(app, "scope")

    state = saved(app)
    approval = state["approvals"].pop("scope")
    assert state == {"step": "Scope", "waiting": {}, "approvals": {}}
    # The prefix keeps secret scanners from taking the id for a key.
    assert approval["message"] == f"chat:{MESSAGE}"
    assert sorted(approval) == ["files", "message"]
    assert sorted(approval["files"]) == ["SCOPE.md", "SPEC.md"]
    assert [path.name for path in planning(app).glob("state*")] == ["state.json"]


def test_the_fingerprint_is_sha256(app: Path) -> None:
    """A known answer, so another version of the goblin can check it too."""
    (planning(app) / "DESIGN.md").write_bytes(b"abc")

    approve(app, "design")

    assert saved(app)["approvals"]["design"]["files"]["DESIGN.md"] == (
        "sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_line_endings_do_not_undo_a_yes(app: Path) -> None:
    """Git on Windows swaps them, and the person sees the same words."""
    approve(app, "design")
    design = planning(app) / "DESIGN.md"
    design.write_bytes(design.read_bytes().replace(b"\n", b"\r\n"))

    assert run(app, "check", "design", *HELD) == 0


@pytest.mark.parametrize("message", ["", "yes, go ahead", "yes\n", "-x", "a" * 101])
def test_the_message_is_an_id_and_not_its_words(
    app: Path, capsys: pytest.CaptureFixture[str], message: str
) -> None:
    """Words don't belong in a public repo."""
    assert run(app, "ask", "scope") == 0
    capsys.readouterr()

    assert run(app, "record", "scope", f"--message={message}", "--from", "chat") == 1

    assert "id or time" in refused(capsys)
    assert saved(app)["approvals"] == {}


def test_a_time_can_point_to_the_message(app: Path) -> None:
    """Some of Claude's apps give messages no id."""
    assert run(app, "ask", "scope") == 0
    assert (
        run(
            app,
            "record",
            "scope",
            "--message",
            "2026-12-25T02:14:07+00:00",
            "--from",
            "chat",
        )
        == 0
    )


@pytest.mark.parametrize(
    "name", ["../IDEA.md", "/etc/hostname", "sheets/../IDEA.md", "state.json", ""]
)
def test_only_planning_files_can_be_covered(
    app: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """The state file changes with every yes, so it can't be part of one."""
    save(app, {})

    assert run(app, "ask", "epic", f"--file={name}") == 1
    assert "Name each file from docs/goblin" in refused(capsys)


def test_a_file_in_a_folder_can_be_covered(app: Path) -> None:
    """Decision sheets have a folder of their own."""
    (planning(app) / "sheets").mkdir()
    (planning(app) / "sheets" / "decide.json").write_text("{}")

    approve(app, "decisions", "sheets/decide.json")

    assert run(app, "check", "decisions", *HELD, "--file", "sheets/decide.json") == 0


def test_a_link_is_refused(
    app: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What it leads to can change with nothing to see in the repo."""
    (tmp_path / "elsewhere.md").write_text("x")
    (planning(app) / "LINK.md").symlink_to(tmp_path / "elsewhere.md")

    assert run(app, "ask", "epic", "--file", "LINK.md") == 1
    assert "LINK.md is a link" in refused(capsys)


def test_a_missing_or_empty_file_cannot_be_shown(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """There'd be nothing to say yes to."""
    (planning(app) / "SPEC.md").write_text("")

    assert run(app, "ask", "scope") == 1
    assert "SPEC.md isn't in " in refused(capsys)
    assert not (planning(app) / "state.json").exists()


def test_a_step_with_no_file_needs_one(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Otherwise the yes would cover nothing."""
    assert run(app, "ask", "setup") == 1
    assert "Name the file that shows what the setup yes covers." in refused(capsys)


def test_a_folder_without_a_plan_has_no_yes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong path never reads as a yes."""
    assert run(tmp_path, "check", "scope") == 1
    assert "There's no docs/goblin in " in refused(capsys)


GOOD = {"SCOPE.md": "sha256:0", "SPEC.md": "sha256:0"}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "null",
        '{"approvals": []}',
        '{"approvals": {}, "waiting": null}',
        '{"approvals": {"scope": "yes"}}',
        '{"approvals": {"scope": {"message": "chat:m"}}}',
        '{"approvals": {"scope": {"message": "chat:m", "files": {}}}}',
        '{"approvals": {"scope": {"message": "chat:m", "files": ["SPEC.md"]}}}',
        '{"approvals": {"scope": {"message": "chat:m", "files": {"../x": "y"}}}}',
        json.dumps({"approvals": {"scope": {"files": GOOD}}}),
        json.dumps({"approvals": {"scope": {"message": "m1", "files": GOOD}}}),
        json.dumps({"approvals": {"scope": {"message": "x chat:m", "files": GOOD}}}),
        json.dumps({"approvals": {"scope": {"message": "chat:Do it", "files": GOOD}}}),
        pytest.param("[" * 200_000, id="nested"),
    ],
)
def test_a_damaged_state_file_holds_no_yes(
    app: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """None of its words get through."""
    (planning(app) / "state.json").write_text(text)

    assert run(app, "check", "scope", *HELD) == 1

    assert refused(capsys) == (
        "state.json is damaged, so no yes in it counts. "
        "Put back its last good version from git, or delete it and ask again.\n"
    )


def test_a_damaged_state_file_is_never_written_over(app: Path) -> None:
    """The good parts may still be worth saving."""
    state = planning(app) / "state.json"
    state.write_text('{"approvals": {"scope"')

    assert run(app, "ask", "scope") == 1

    assert state.read_text() == '{"approvals": {"scope"'


def test_a_made_up_fingerprint_does_not_count(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Copying a yes from another app or version gives the wrong one."""
    save(app, {"approvals": {"scope": {"message": f"chat:{MESSAGE}", "files": GOOD}}})

    assert run(app, "check", "scope", *HELD) == 1
    assert "SCOPE.md and SPEC.md changed after" in refused(capsys)
