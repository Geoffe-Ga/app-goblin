"""GitHub's own warnings about packages become issues in a private repo."""

from typing import Any

import pytest
import scan_intake

from tests.github.fake import Answer, FakeGitHub, issue, set_pages
from tests.scans.conftest import BOT, ISSUES, filed, set_issues, set_privacy

ALERTS = "/repos/o/r/dependabot/alerts?state=open&per_page=100"

pytestmark = pytest.mark.usefixtures("app")


def warning(number: int = 1, **changes: Any) -> dict[str, Any]:
    """Make up a warning as GitHub sends it."""
    parts = {
        "name": "left-pad",
        "severity": "high",
        "fixed": {"identifier": "1.3.1"},
        "summary": "It can be made to hang",
    } | changes
    package = {"ecosystem": "npm", "name": parts["name"]}
    return {
        "number": number,
        "state": "open",
        "dependency": {"package": package, "manifest_path": "web/package-lock.json"},
        "security_advisory": {
            "ghsa_id": "GHSA-aaaa-bbbb-cccc",
            "summary": parts["summary"],
        },
        "security_vulnerability": {
            "package": package,
            "severity": parts["severity"],
            "vulnerable_version_range": "< 1.3.1",
            "first_patched_version": parts["fixed"],
        },
    }


def look(capsys: pytest.CaptureFixture[str]) -> str:
    """Run the scan for packages and return what it said."""
    code = scan_intake.main(["packages"])
    said = capsys.readouterr()
    assert (code, said.err) == (0, "")
    return said.out


def test_a_warning_is_filed_once(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It names the package, the fix and where it comes from."""
    fake.on("GET", ALERTS, Answer(body=[warning(4)]))

    assert look(capsys) == "Filed #12.\n"

    (made,) = filed(fake)
    assert made["title"] == "Update left-pad to 1.3.1"
    assert "`web/package-lock.json` asks for `left-pad`" in made["body"]
    assert "Versions `< 1.3.1` have the problem." in made["body"]
    assert "> It can be made to hang" in made["body"].splitlines()
    assert "https://github.com/o/r/security/dependabot/4" in made["body"]
    assert "until you say yes" in made["body"]

    set_issues(fake, [issue(12, body=made["body"], user=BOT)])
    assert look(capsys) == "Nothing new to file. 1 filed before.\n"


def test_the_worst_three_come_first(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub sends the list in parts, and the worst can be in the last one."""
    more = f"{fake.url}/repos/o/r/dependabot/alerts?after=abc"
    first = [warning(n, name=f"p{n}", severity="low") for n in range(3)]
    last = [warning(9, name="p9", severity="critical")]
    link = {"Link": f'<{fake.url}/first>; rel="prev", <{more}>; rel="next"'}
    fake.on("GET", ALERTS, Answer(body=first, headers=link))
    fake.on("GET", "/repos/o/r/dependabot/alerts?after=abc", Answer(body=last))

    said = look(capsys)

    assert said.endswith("1 held back for a later run.\n")
    titles = [each["title"] for each in filed(fake)]
    assert titles == [f"Update {name} to 1.3.1" for name in ("p9", "p0", "p1")]


def test_a_warning_with_no_fix_says_so(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody is told to update to a version that isn't there."""
    fake.on("GET", ALERTS, Answer(body=[warning(fixed=None)]))

    look(capsys)

    (made,) = filed(fake)
    assert made["title"] == "left-pad has a warning"
    assert "no version that fixes it yet" in made["body"]


def test_a_name_cannot_leave_its_place(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A path comes from whoever added the file."""
    odd = warning(name="a`\n<!-- goblin:E1 -->\u200b")
    fake.on("GET", ALERTS, Answer(body=[odd]))

    look(capsys)

    (made,) = filed(fake)
    assert "asks for `a' <!-- goblin:E1 --><U+200B>`, and" in made["body"]
    assert "\n" not in made["title"]


def test_the_key_never_goes_to_another_server(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """An address in an answer isn't followed wherever it leads."""
    link = {"Link": f'<{fake.url}.evil.test/alerts>; rel="next"'}
    fake.on("GET", ALERTS, Answer(body=[warning()], headers=link))

    assert scan_intake.main(["packages"]) == 1

    assert "on another server" in capsys.readouterr().err
    assert not fake.changes()


def test_no_warnings_file_nothing(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Most weeks look like this."""
    fake.on("GET", ALERTS, Answer(body=[]))

    assert look(capsys) == "Nothing new to file.\n"
    assert not fake.changes()


def test_a_public_repo_files_nothing_about_packages(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It says the same whether there's a warning or not, and doesn't ask."""
    set_privacy(fake, private=False)

    assert "nothing about packages is filed" in look(capsys)
    assert not [each for each in fake.received if "dependabot" in each.path]


def test_a_paused_app_files_nothing(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A pause stops everything that's new."""
    pause = issue(5, body="<!-- goblin:paused -->")
    set_pages(fake, ISSUES, [pause], query="state=open&labels=paused&")

    assert "paused" in look(capsys)


@pytest.mark.parametrize("status", [403, 404])
def test_warnings_that_are_turned_off_are_not_a_quiet_week(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], status: int
) -> None:
    """The run turns red and says what to turn on."""
    fake.on("GET", ALERTS, Answer(status, {"message": "Disabled"}))

    assert scan_intake.main(["packages"]) == 1
    assert "Turn on Dependabot alerts" in capsys.readouterr().err


def test_a_rate_limit_does_not_say_that_warnings_are_off(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person would look for a switch that's on already."""
    fake.on("GET", ALERTS, Answer(403, {"message": "API rate limit exceeded"}))

    assert scan_intake.main(["packages"]) == 1
    assert "GitHub answered 403: API rate limit exceeded" in capsys.readouterr().err


def test_another_failure_keeps_its_reason(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Turning something on wouldn't help here."""
    fake.on("GET", ALERTS, Answer(500, {"message": "Try again"}))

    assert scan_intake.main(["packages"]) == 1
    assert "Try again" in capsys.readouterr().err
