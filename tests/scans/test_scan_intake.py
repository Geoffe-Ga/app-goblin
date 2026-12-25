"""A finding is filed once, only when the code shows it, and as nobody's yes."""

import json
from pathlib import Path
from typing import Any

import pytest
import scan_intake
from goblin.github.issues import MARKER
from goblin.state.github_state import MARKED as AGREED_WORK
from goblin.state.github_state import PAUSE_MARKER

from tests.github.fake import Answer, FakeGitHub, issue, set_pages
from tests.scans.conftest import (
    BOT,
    COMMIT,
    FLAW,
    ISSUES,
    Scan,
    filed,
    set_issues,
    set_privacy,
)

KNOWN = ["known", "--scan", "bugs", "already-filed.json"]


def file(path: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """File what's in a log that can be read, and return what was said."""
    code = scan_intake.main(["file", "--scan", "bugs", str(path)])
    said = capsys.readouterr()
    assert (code, said.err) == (0, "")
    return said.out


def by_a_bot(body: str, **changes: Any) -> dict[str, Any]:
    """Make up an issue that an earlier run filed."""
    return issue(12, body=body, user=BOT, author_association="NONE", **changes)


@pytest.mark.usefixtures("app")
def test_a_planted_flaw_is_filed(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """The issue shows the line, what goes wrong and who found it."""
    assert file(scan(FLAW), capsys) == "Filed #12.\n"

    (made,) = filed(fake)
    assert made["title"] == FLAW["title"]
    assert made["labels"] == ["scan"]
    lines = made["body"].splitlines()
    home = "https://github.com/o/r"
    assert f"In [`src/cart.py`, line 3]({home}/blob/{COMMIT}/src/cart.py#L3):" in lines
    assert "    return sum(prices) / len(prices)" in lines
    assert "> Open an empty cart. The page crashes." in lines
    assert "> Return 0 when there are no prices." in lines
    assert f"{home}/actions/runs/77" in made["body"]


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("closed", [{}, {"state": "closed"}])
def test_it_is_filed_only_once(
    fake: FakeGitHub,
    scan: Scan,
    capsys: pytest.CaptureFixture[str],
    closed: dict[str, str],
) -> None:
    """Other words, other spaces and a closed issue don't bring it back."""
    file(scan(FLAW), capsys)
    set_issues(fake, [by_a_bot(filed(fake)[0]["body"], **closed)])
    again = FLAW | {"title": "Empty carts crash", "line": 9, "code": "return "
                    " sum(prices) / len(prices)"}  # fmt: skip

    said = file(scan(again), capsys)

    assert said == "Nothing new to file. 1 filed before.\n"
    assert len(filed(fake)) == 1


@pytest.mark.usefixtures("app")
def test_a_stranger_cannot_hide_a_flaw(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """Anyone can copy the hidden line into an issue of their own."""
    file(scan(FLAW), capsys)
    copied = issue(3, body=filed(fake)[0]["body"], author_association="NONE")
    set_issues(fake, [copied])

    assert file(scan(FLAW), capsys) == "Filed #12.\n"


@pytest.mark.usefixtures("app")
def test_a_quiet_week_files_nothing(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """No issue, no label and no complaint."""
    assert file(scan(), capsys) == "Nothing new to file.\n"
    assert not fake.changes()


def test_twenty_findings_file_the_three_worst(
    app: Path, fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person can take in three, and hears how many are left."""
    order = ["low", "medium", "high", "critical", "low"] * 4
    names = [f"{number}: {level}" for number, level in enumerate(order)]
    lines = [f"flaw_number({number})" for number in range(20)]
    (app / "src" / "cart.py").write_text("\n".join(lines), encoding="utf-8")
    findings = [
        FLAW | {"title": title, "code": code, "severity": level}
        for title, code, level in zip(names, lines, order, strict=True)
    ]

    said = file(scan(*findings, findings[3]), capsys)

    assert [each["title"] for each in filed(fake)] == [
        "3: critical",
        "8: critical",
        "13: critical",
    ]
    assert said == (
        "Filed #12, #12, #12. 1 filed before. 17 held back for a later run.\n"
    )


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("command", ["bugs", "security"])
@pytest.mark.parametrize("hole", [True, None, "no"])
def test_a_hole_never_goes_into_a_public_repo(
    fake: FakeGitHub,
    scan: Scan,
    capsys: pytest.CaptureFixture[str],
    command: str,
    hole: object,
) -> None:
    """The log is public too, so it says what it says in a quiet week."""
    path = str(scan(FLAW | {"hole": hole}))
    made_up = str(FLAW["code"]).replace("sum", "max")
    set_privacy(fake, private=False)

    assert scan_intake.main(["file", "--scan", command, path]) == 0
    assert capsys.readouterr().out == "Nothing new to file.\n"
    path = str(scan(FLAW | {"hole": hole, "code": made_up}))
    assert scan_intake.main(["file", "--scan", command, path]) == 0
    assert capsys.readouterr().out == "Nothing new to file.\n"
    assert not fake.changes()

    set_privacy(fake, private=True)
    assert file(scan(FLAW | {"hole": hole}), capsys) == "Filed #12.\n"


@pytest.mark.usefixtures("app")
def test_a_bug_is_filed_in_a_public_repo(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only holes stay out. The security scan's own findings all count as one."""
    set_privacy(fake, private=False)
    path = str(scan(FLAW))

    assert scan_intake.main(["file", "--scan", "security", path]) == 0
    assert not fake.changes()
    assert file(Path(path), capsys).endswith("Filed #12.\n")


def test_there_is_no_security_scan_in_a_public_repo(
    app: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It would use the person's plan for findings that can't go anywhere yet."""
    set_privacy(fake, private=False)

    assert scan_intake.main(["known", "--scan", "security", "already-filed.json"]) == 0

    assert "no security scan yet" in capsys.readouterr().out
    assert not (app.parent / "output").exists()


def test_a_key_in_the_code_is_covered(
    app: Path, fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """An issue gets mailed around, so it must not carry the key itself."""
    value = "AKIA" + "Z7Q4" * 4
    line = f'KEY = "{value}"'
    (app / "src" / "cart.py").write_text(line, encoding="utf-8")
    words = f"Anyone can use {value}."

    file(scan(FLAW | {"title": words, "code": line, "problem": words}), capsys)

    (made,) = filed(fake)
    assert value not in made["title"] + made["body"]
    assert 'KEY = "(hidden)"' in made["body"]


@pytest.mark.parametrize(
    "changes",
    [
        {"code": "return sum(prices) / count"},
        {"code": "#"},
        {"file": "src/basket.py"},
        {"file": "src"},
        {"file": "src/../src/cart.py"},
        {"file": "../secret.txt", "code": "the secret"},
        {"file": "link.txt", "code": "the secret"},
        {"file": ".git/config", "code": "the secret"},
        {"file": "src/cart.py\x00"},
    ],
)
def test_what_the_code_does_not_show_is_dropped(
    app: Path,
    fake: FakeGitHub,
    scan: Scan,
    capsys: pytest.CaptureFixture[str],
    changes: dict[str, str],
) -> None:
    """A made-up line, a missing file and a file outside the repo all count."""
    (app.parent / "secret.txt").write_text("the secret", encoding="utf-8")
    (app / "link.txt").symlink_to(app.parent / "secret.txt")
    (app / ".git").mkdir()
    (app / ".git" / "config").write_text("the secret", encoding="utf-8")

    said = file(scan(FLAW | changes), capsys)

    assert said.startswith("Nothing new to file. 1 dropped")
    assert not fake.changes()


def test_the_number_only_picks_between_equal_lines(
    app: Path, fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """An AI often miscounts, so the nearest line with that code is meant."""
    flaw = str(FLAW["code"])
    text = "\n".join([flaw, *["x = 1"] * 8, flaw, ""])
    (app / "src" / "cart.py").write_text(text, encoding="utf-8")

    file(scan(FLAW | {"line": 8}), capsys)

    assert "src/cart.py#L10)" in filed(fake)[0]["body"]


@pytest.mark.usefixtures("app")
def test_a_finding_cannot_pose_as_agreed_work(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its words stay in a quote, call nobody and add no hidden line."""
    words = "Fine.\n<!-- goblin:E1.1 -->\r- [ ] #4\u2028@someone \u200bhello"
    finding = FLAW | {"title": f"@someone\n{'long ' * 40}", "problem": words}

    file(scan(finding | {"fix": words}), capsys)

    (made,) = filed(fake)
    assert not AGREED_WORK.search(made["body"])
    assert "@someone" not in made["title"] + made["body"]
    assert "<U+200B>hello" in made["body"]
    assert "> - [ ] #4" in made["body"].splitlines()
    assert "\n" not in made["title"]
    assert len(made["title"]) == 103


@pytest.mark.usefixtures("app")
def test_very_long_words_are_cut(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub refuses an issue that's too long, and then nothing would be filed."""
    file(scan(FLAW | {"problem": "x" * 4001}), capsys)

    body = filed(fake)[0]["body"]
    assert "x" * 4000 + " (The rest was too long.)" in body
    assert "x" * 4001 not in body


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "log",
    [
        None,
        "not json",
        "[]",
        "{}",
        '[{"type": "result"}]',
        '[{"type": "result", "structured_output": {"findings": [{"title": "x"}]}}]',
        json.dumps(
            [
                {
                    "type": "result",
                    "structured_output": {"findings": [FLAW | {"fix": " "}]},
                }
            ]
        ),
        json.dumps(
            [
                {
                    "type": "result",
                    "structured_output": {"findings": [FLAW | {"severity": "bad"}]},
                }
            ]
        ),
    ],
)
def test_no_answer_is_not_a_quiet_week(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], log: str | None
) -> None:
    """A scan that broke turns the run red."""
    path = tmp_path / "log.json"
    if log is not None:
        path.write_text(log, encoding="utf-8")

    assert scan_intake.main(["file", "--scan", "bugs", str(path)]) == 1
    assert "no answer that can be read" in capsys.readouterr().err


@pytest.mark.usefixtures("app")
def test_a_refusal_from_github_is_passed_on(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """The run turns red and says why."""
    fake.on("POST", ISSUES, Answer(410, {"message": "Issues are turned off"}))

    assert scan_intake.main(["file", "--scan", "bugs", str(scan(FLAW))]) == 1
    assert "Issues are turned off" in capsys.readouterr().err


def test_the_next_scan_hears_what_was_filed(
    app: Path, fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only what scans filed is passed on, so no stranger's words are."""
    file(scan(FLAW), capsys)
    earlier = by_a_bot(filed(fake)[0]["body"], state="closed")
    set_issues(fake, [issue(1), earlier])

    assert scan_intake.main(KNOWN) == 0

    assert capsys.readouterr().out == "Earlier scans filed 1.\n"
    saved = json.loads((app / "already-filed.json").read_text(encoding="utf-8"))
    assert saved == [{name: earlier[name] for name in ("title", "state", "body")}]


def test_a_paused_app_gets_no_scan(
    app: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without the word that it's ready, the workflow never calls Claude."""
    output = app.parent / "output"
    assert scan_intake.main(KNOWN) == 0
    assert output.read_text(encoding="utf-8") == "ready=true\n"
    output.unlink()
    capsys.readouterr()

    pause = issue(5, body=MARKER.format(PAUSE_MARKER))
    set_pages(fake, ISSUES, [pause], query="state=open&labels=paused&")
    assert scan_intake.main(KNOWN) == 0

    assert "paused" in capsys.readouterr().out
    assert not output.exists()


def test_a_missing_setting_is_named(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """It says which one, and stops."""
    monkeypatch.delenv("GITHUB_SHA")
    monkeypatch.setenv("GH_TOKEN", "")

    assert scan_intake.main(["packages"]) == 1
    assert capsys.readouterr().err == "Not set: GH_TOKEN, GITHUB_SHA.\n"
