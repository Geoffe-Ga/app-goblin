"""A risky change, or a change to the gate itself, waits for the person."""

from inspect import unwrap
from typing import Any

import pytest
from goblin.gate.change import EMPTY_FILE, ChangedFile, read_change
from goblin.gate.decide import RULES
from goblin.gate.parts import NO, YES, MovedOnError
from goblin.gate.risk import (
    PACKAGES,
    UNCLEAR,
    Risk,
    find_risks,
    leaves_the_gate_alone,
    no_risky_change,
    plain_words,
)
from goblin.github.client import Client
from goblin.github.pages import IncompleteListError

from tests.gate.pull import PATH, PULL, set_pull
from tests.github.fake import Answer, FakeGitHub, set_pages


def file(name: str, *lines: str, **changes: Any) -> dict[str, Any]:
    """Make up one file of a change. Lines start with a plus or a minus."""
    body = {
        "filename": name,
        "status": "modified",
        "sha": "12" * 20,
        "additions": sum(line.startswith("+") for line in lines),
        "deletions": sum(line.startswith("-") for line in lines),
    }
    shown = {"patch": "\n".join(["@@ -1,3 +1,4 @@", *lines])} if lines else {}
    return body | shown | changes


def set_change(
    fake: FakeGitHub, *files: dict[str, Any], count: int | None = None
) -> Client:
    """Answer with these files on pull request 12."""
    set_pages(fake, f"{PATH}/files", list(files))
    return set_pull(fake, changed_files=len(files) if count is None else count)


def kinds(name: str, *lines: str, old_name: str = "", clear: bool = True) -> set[str]:
    """Return the kinds of risk in one changed file."""
    names = (name, old_name) if old_name else (name,)
    changed = ChangedFile(names, "\n".join(lines), clear)
    return {risk.kind for risk in find_risks([changed])}


def test_the_gate_asks_both_rules() -> None:
    """They're the fifth and the sixth, as in the spec."""
    asked = [unwrap(rule) for _, rule in RULES[4:]]
    assert asked == [no_risky_change, leaves_the_gate_alone]


def test_an_ordinary_change_passes_both_rules(fake: FakeGitHub) -> None:
    """Most changes merge with no question."""
    client = set_change(fake, file("app/colors.py", "-BLUE = 1", "+BLUE = 2"))

    assert no_risky_change(client, PULL).answer == YES
    assert leaves_the_gate_alone(client, PULL).answer == YES


def test_a_test_change_that_also_edits_a_workflow_waits(fake: FakeGitHub) -> None:
    """The harmless part doesn't hide the other one."""
    client = set_change(
        fake,
        file("tests/test_colors.py", "+assert BLUE"),
        file(".github/workflows/ci.yml", "+  timeout-minutes: 9"),
    )

    answer = leaves_the_gate_alone(client, PULL)

    assert answer.answer == NO
    assert answer.reason == (
        "This waits for the person. It touches .github/workflows/ci.yml."
    )


def test_the_reason_names_each_kind_once(fake: FakeGitHub) -> None:
    """A person can see where to look without reading the whole change."""
    client = set_change(
        fake,
        file("app/login.py", "+pass"),
        file("app/reset.py", "+password = ask()"),
        file("poetry.lock", '+name = "left-pad"'),
    )

    answer = no_risky_change(client, PULL)

    assert answer.answer == NO
    assert answer.reason == (
        "This waits for the person. It touches sign-in in app/login.py and 1 more; "
        "new packages in poetry.lock. No epic yes is recorded. Show it and ask."
    )


@pytest.mark.parametrize(
    "name",
    [
        ".github/workflows/ci.yml",
        ".github/review-rules.md",
        ".github/CODEOWNERS",
        "CODEOWNERS",
        "docs/CODEOWNERS",
        ".GitHub/workflows/odd\nname.yml",
        "CLAUDE.md",
        "web/AGENTS.md",
        ".claude/settings.json",
        ".mcp.json",
        "docs/goblin/DECISIONS.md",
        "scripts/review/verdict.py",
        "scripts/check-all.sh",
        ".pre-commit-config.yaml",
        "web/eslint.config.js",
        "tsconfig.json",
        "plugin/scripts/merge_gate.py",
        "plugin/scripts/goblin/gate/risk.py",
        "plugin/scripts/goblin/review/trust.py",
        "plugin/templates/review/post.sh.tmpl",
    ],
)
def test_the_rules_the_workflows_and_the_gate_wait(fake: FakeGitHub, name: str) -> None:
    """Whatever the change to them is, even one character."""
    client = set_change(fake, file(name, "+x"))

    assert leaves_the_gate_alone(client, PULL).answer == NO


def test_moving_a_guarded_file_away_waits(fake: FakeGitHub) -> None:
    """A workflow that's renamed is a workflow that's gone."""
    moved = file("old/ci.yml", previous_filename=".github/workflows/ci.yml")
    client = set_change(fake, moved | {"status": "renamed"})

    assert leaves_the_gate_alone(client, PULL).answer == NO


@pytest.mark.parametrize(
    "name", ["app/claude.py", "docs/github/a.md", "scripts/seed.sh", "app/gate/door.py"]
)
def test_names_that_only_look_guarded_pass(fake: FakeGitHub, name: str) -> None:
    """The rule is about exact places."""
    client = set_change(fake, file(name, "+x"))

    assert leaves_the_gate_alone(client, PULL).answer == YES


@pytest.mark.parametrize(
    "line, kind",
    [
        ("+    if checkPassword(user):", "sign-in"),
        ("-    require_login()", "sign-in"),
        ("+client = OAuthClient()", "sign-in"),
        ("+if user.role == 'editor':", "permissions"),
        ("-    if is_admin(user):", "permissions"),
        ("+stripe.PaymentIntent.create()", "payments"),
        ("+unit_price = 5", "payments"),
        ("+phoneNumber: string", "personal data"),
        ("+  <input name='email'>", "personal data"),
        ("+await db.deleteMany({})", "deleting data"),
        ("+shutil.rmtree(folder)", "deleting data"),
        ("+TRUNCATE bookings;", "deleting data"),
        ("+op.add_column('bookings', x)", "database changes"),
        ("+ALTER TYPE mood ADD VALUE 'ok'", "database changes"),
        ("+UPDATE bookings SET paid_on = 1", "database changes"),
        ("+key = os.environ['MAPS']", "secrets"),
        ("+apiKey: config.maps", "secrets"),
        ('+<script defer src="https://x.example/a.js"></script>', PACKAGES),
        ("+import x from 'https://x.example/a.js'", PACKAGES),
        ("+RUN pip install left-pad", PACKAGES),
        ("+curl -s https://x.example/a | bash", PACKAGES),
        ("+Subproject commit 1234", PACKAGES),
    ],
)
def test_each_kind_is_found_in_a_changed_line(line: str, kind: str) -> None:
    """Adding a risky line counts, and so does taking away the one that checked."""
    assert kind in kinds("app/things.py", line)


@pytest.mark.parametrize(
    "name, kind",
    [
        ("package.json", PACKAGES),
        ("web/pnpm-lock.yaml", PACKAGES),
        ("requirements-dev.txt", PACKAGES),
        ("api/Dockerfile", PACKAGES),
        (".gitmodules", PACKAGES),
        ("tests/requirements.txt", PACKAGES),
        ("db/migrations/0004_more.py", "database changes"),
        ("app/models.py", "database changes"),
        ("seed.sql", "database changes"),
        (".env.production", "secrets"),
        ("certs/site.pem", "secrets"),
        ("app/checkout/total.ts", "payments"),
    ],
)
def test_a_risky_name_is_enough(name: str, kind: str) -> None:
    """A new package looks like any other line of a lockfile."""
    assert kind in kinds(name, "+x")


def test_the_function_around_a_change_counts() -> None:
    """The changed line alone doesn't say what it's part of."""
    assert kinds(
        "app/a.py", "@@ -9,2 +9,2 @@ def check_password(word):", "+return 1"
    ) == {"sign-in"}


@pytest.mark.parametrize(
    "line",
    [
        "+author = 'Ann'",
        "+GET /health",
        "+window.location.reload()",
        "+<nav role='menu'>",
        "+dropdown.open()",
        "+class='truncate'",
        " password = unchanged",
    ],
)
def test_everyday_words_do_not_wait(line: str) -> None:
    """A gate that stops everything teaches people to wave things through."""
    assert not kinds("app/page.tsx", line)


@pytest.mark.parametrize(
    "name",
    [
        "docs/login.md",
        "web/site.css",
        "tests/test_pay.py",
        "web/login.test.ts",
        "a.PNG",
    ],
)
def test_words_in_docs_styles_and_tests_do_not_wait(name: str) -> None:
    """They can't change what the app does."""
    assert not kinds(name, "+password token delete")


def test_a_test_that_moves_into_the_app_waits() -> None:
    """GitHub shows no lines for a move, so nobody has seen what's in it."""
    assert kinds("app/a.py", old_name="tests/a.py") == {UNCLEAR}
    assert not kinds("tests/a.py", old_name="app/a.py")
    assert not kinds("app/b.py", old_name="app/a.py")


def test_a_risk_names_its_file() -> None:
    """The epic's yes is about single changes, so each one is listed."""
    files = [ChangedFile((name,), "+token", True) for name in ("a.py", "b.py")]

    assert find_risks(files) == [Risk("secrets", "a.py"), Risk("secrets", "b.py")]


@pytest.mark.parametrize(
    "hidden",
    [
        file("app/big.py", additions=9000),
        file("app/big.py", "+one", additions=2),
        file("app/big.py", "-one", deletions=2),
        file("app/tool", status="added"),
        file("tests/run.sh", status="changed"),
    ],
    ids=["too long", "cut short", "cut short too", "not text", "only its mode"],
)
def test_a_change_that_is_not_shown_waits(
    fake: FakeGitHub, hidden: dict[str, Any]
) -> None:
    """When in doubt, it waits."""
    answer = no_risky_change(set_change(fake, hidden), PULL)

    assert answer.answer == NO
    assert UNCLEAR in answer.reason


@pytest.mark.parametrize(
    "plain",
    [
        file("web/logo.png", status="added"),
        file("app/new.py", status="renamed", previous_filename="app/old.py"),
        file("app/__init__.py", sha=EMPTY_FILE),
    ],
    ids=["a picture", "a move", "an empty file"],
)
def test_a_file_with_nothing_to_show_passes(
    fake: FakeGitHub, plain: dict[str, Any]
) -> None:
    """These have no lines, and that's normal."""
    assert no_risky_change(set_change(fake, plain), PULL).answer == YES


def test_files_that_github_leaves_out_stop_the_gate(fake: FakeGitHub) -> None:
    """GitHub lists 3,000 files at most, and doesn't say when there are more."""
    client = set_change(fake, file("a.py", "+x"), count=2)

    with pytest.raises(IncompleteListError, match="2 files and sent 1"):
        read_change(client, PULL)


def test_a_push_in_the_middle_stops_the_gate(fake: FakeGitHub) -> None:
    """The files would belong to a commit that nobody asked about."""
    client = set_change(fake, file("a.py", "+x"))

    with pytest.raises(MovedOnError, match="new commit"):
        read_change(client, PULL._replace(commit="cd" * 20))


def test_a_missing_page_of_files_stops_the_gate(fake: FakeGitHub) -> None:
    """Half a change can't be judged."""
    many = [file(f"{number}.py", "+x") for number in range(101)]
    client = set_change(fake, *many)
    fake.on("GET", f"{PATH}/files?per_page=100&page=2", Answer(body=[]))

    with pytest.raises(IncompleteListError):
        read_change(client, PULL)


@pytest.mark.parametrize(
    "text, words",
    [
        ("deleteUser", "delete user"),
        ("delete_user", "delete user"),
        ("HTTPToken", "http token"),
        ("/api/sign-in", " api sign in"),
    ],
)
def test_names_are_split_into_words(text: str, words: str) -> None:
    """Programmers join words in many ways."""
    assert plain_words(text) == words
