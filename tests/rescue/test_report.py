"""The report has its four parts in order, and promises nothing."""

import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import rescue_audit
import rescue_report
from goblin.rescue.checks.leaks import write_data
from goblin.rescue.checks.report import (
    TEMPLATE,
    ReportError,
    find_promises,
    write_report,
)
from goblin.rescue.checks.result import Leak, Result
from goblin.safety.registries import SILENT, NoAnswerError

GUIDE = (
    Path(__file__).parents[2]
    / "plugin"
    / "skills"
    / "rescue-audit"
    / "references"
    / "leaks.md"
)
FOUND = Result(
    checked=["Keys, in 9 files."],
    leaks=[
        Leak("key in the code", "MAIL_KEY is in the code.", ".env, line 1"),
        Leak("open table", "Anyone can read the notes table.", "notes.sql, line 2"),
        Leak("published hole", "glaze 1.0.0 has a published hole.", "package.json"),
    ],
    fine=["PAY_KEY is made to be public."],
    unsure=["Is the timetable public?"],
)
EMPTY = write_data(Result())


def part(report: str, title: str) -> str:
    """Return one part of a report."""
    return re.split(rf"^## {title}\n\n", report, flags=re.MULTILINE)[1].split("\n## ")[
        0
    ]


def save(folder: Path, name: str, text: str) -> Path:
    """Write a file in the waiting folder."""
    path = folder / "docs" / "goblin" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_the_four_parts_come_in_order() -> None:
    """Checked, found, fixed and not checked, each with what belongs there."""
    report = write_report(write_data(FOUND), {2: 13, 1: 12})

    titles = re.findall(r"^## (.+)$", report, re.MULTILINE)
    assert titles == ["Checked", "Found", "Fixed", "Not checked"]
    assert part(report, "Checked").startswith("- Keys, in 9 files.\n\nFine as it was:")
    assert "- PAY_KEY is made to be public." in part(report, "Checked")
    assert part(report, "Found").strip() == (
        "1. Anyone can read the notes table. Where: notes.sql, line 2.\n"
        "2. MAIL_KEY is in the code. Where: .env, line 1.\n"
        "3. glaze 1.0.0 has a published hole. Where: package.json."
    )
    assert part(report, "Fixed").strip() == (
        "- Number 1, in #12.\n- Number 2, in #13.\n- **Still open:** 3."
    )
    assert report.endswith("- Is the timetable public?\n")
    assert "**The live site and the real database.**" in part(report, "Not checked")


def test_nothing_is_called_fixed_before_it_is() -> None:
    """A list of leaks isn't a list of repairs."""
    report = write_report(write_data(FOUND), {})

    assert part(report, "Fixed").strip() == "- **Still open:** 1, 2, 3."


def test_a_finished_repair_leaves_nothing_open() -> None:
    """The line about what's open goes away."""
    report = write_report(write_data(FOUND), {1: 12, 2: 13, 3: 14})

    assert "Still open" not in report


def test_an_audit_that_found_nothing_promises_nothing() -> None:
    """An empty part could be taken for a clean app."""
    report = write_report(EMPTY, {})

    assert part(report, "Found").strip() == "Nothing, in what was looked at."
    assert part(report, "Fixed").strip() == "There was nothing to fix."
    assert "- Nothing was noted." in part(report, "Checked")
    assert report.endswith("these checks can't.\n")


@pytest.mark.parametrize(
    "words",
    [
        "Your app is secure.",
        "SECURE now",
        "It has been secured",
        "It runs securely.",
        "This is GDPR compliant.",
        "in full compliance with the law",
        "There are no vulnerabilities.",
        "no known vulnerabilities",
        "No\nvulnerability was left",
        "It's bug-free!",
    ],
)
def test_a_promise_fails_the_check(
    tmp_path: Path, words: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """No check can show any of these."""
    path = save(tmp_path, "RESCUE.md", f"# Rescue report\n\n{words}\n")

    assert rescue_report.main(["check", str(path)]) == 1
    error = capsys.readouterr().err
    assert error.startswith("Line 3 says ")
    assert "No check can show that." in error


@pytest.mark.parametrize(
    "words",
    [
        "The members table was insecure.",
        "secure-json-parse 2.7.0 has a published hole.",
        "@fastify/secure-session, python-secure and secure.py exist.",
        "SECURE_KEY is in the code.",
        "Two published vulnerabilities were found.",
        "It isn't complete.",
    ],
)
def test_a_name_isnt_a_promise(
    tmp_path: Path, words: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A package can't help what it's called."""
    path = save(tmp_path, "RESCUE.md", words)

    assert rescue_report.main(["check", str(path)]) == 0
    assert capsys.readouterr().out.startswith("The report promises nothing")


def test_the_template_promises_nothing() -> None:
    """Every report starts from it."""
    assert not list(find_promises(TEMPLATE.read_text(encoding="utf-8")))


def test_a_promise_from_the_audit_stops_the_report() -> None:
    """Words can slip in from the app."""
    data = write_data(Result(fine=["The login is secure."]))

    with pytest.raises(ReportError, match='Line 11 says "secure"'):
        write_report(data, {})


@pytest.mark.parametrize("data", ["{", "[]", "{}", '{"checked": []}', EMPTY[:-9]])
def test_damaged_data_is_refused(data: str) -> None:
    """Half a report would look like a whole one."""
    with pytest.raises(ReportError, match="Run that again"):
        write_report(data, {})


@pytest.mark.parametrize("number", [0, 4])
def test_a_number_that_isnt_on_the_list_is_refused(number: int) -> None:
    """The wrong leak would be called fixed."""
    with pytest.raises(ReportError, match=f"no number {number} on the list"):
        write_report(write_data(FOUND), {number: 12})


@pytest.mark.parametrize("again", ["1=13", "1=12"])
def test_a_number_that_is_given_twice_is_refused(
    tmp_path: Path, again: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keeping one would drop the other without a word."""
    save(tmp_path, "audit.json", write_data(FOUND))
    folder = ["--folder", str(tmp_path)]

    assert rescue_report.main(["write", *folder, "--fixed=1=12", f"--fixed={again}"])

    assert capsys.readouterr().err == (
        "Number 1 is there twice. Name only the pull request that closed it.\n"
    )
    assert not (tmp_path / "docs" / "goblin" / "RESCUE.md").exists()


def test_the_report_follows_an_audit(
    app: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The sample app's own list goes in, and its report comes out."""

    def no_answer(_url: str, _body: object = None) -> Any:
        """Stand in for registries that can't be reached."""
        raise NoAnswerError(SILENT)

    folder = ["--folder", str(tmp_path)]
    assert rescue_audit.main(["--app", str(app), *folder], no_answer) == 0
    capsys.readouterr()

    assert rescue_report.main(["write", *folder, "--fixed", "1=#7"]) == 0

    report = capsys.readouterr().out
    saved = tmp_path / "docs" / "goblin" / "RESCUE.md"
    assert report == saved.read_text(encoding="utf-8")
    assert "1. PAYMENTS_SECRET_KEY (a Stripe key)" in part(report, "Found")
    assert "- Number 1, in #7." in part(report, "Fixed")
    assert "Nobody tried who can open the tables" in part(report, "Not checked")


def test_a_missing_audit_is_said(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """There's nothing to report on yet."""
    assert rescue_report.main(["write", "--folder", str(tmp_path)]) == 1
    assert "audit.json" in capsys.readouterr().err


def test_a_fix_with_no_pull_request_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person has to be able to look it up."""
    with pytest.raises(SystemExit) as stopped:
        rescue_report.main(["write", "--folder", str(tmp_path), "--fixed", "1"])

    assert stopped.value.code == 2
    assert "write the leak's number and its pull request" in capsys.readouterr().err


def test_the_commands_on_the_page_are_ones_the_script_takes() -> None:
    """A renamed option would leave the person without a report."""
    commands = re.findall(
        r"rescue_report\.py\" (.+)", GUIDE.read_text(encoding="utf-8")
    )
    parser = rescue_report.build_parser()

    write, check = (parser.parse_args(shlex.split(command)) for command in commands)

    assert write.run is rescue_report.run_write
    assert write.fixed == [(1, 12), (2, 13)]
    assert check.run is rescue_report.run_check
    assert check.file.name == "RESCUE.md"
