"""Keys and passwords live on Railway. Their names show, and their values never do."""

from pathlib import Path

import pytest
from deploy import main
from goblin.deploy.secrets import UNEXPLAINED, Needed, find_in_code, find_needed

from tests.deploy.conftest import keep

# Put together here, so that no scanner takes this file for a leak.
MADE_UP_KEY = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc"
EXAMPLE = """\
# Where the bookings are kept.
# Railway makes this one.
DATABASE_URL=postgres://localhost/salon

# Sends the reminders by email.
export MAIL_KEY=

PLAIN=1
"""
SETTINGS = """\
import os
from os import environ, getenv

DATABASE = os.environ["DATABASE_URL"]
MAIL = os.environ.get("MAIL_KEY")
LOUD = getenv("LOUD", "no")
TEXT = environ["SMS_KEY"]
PORT = os.getenv("PORT")
COMMIT = os.getenv("RAILWAY_GIT_COMMIT_SHA")
ALSO = {}.get("NOT_A_SETTING"), os.environ[TEXT], os.getenv()
HOME = os.getenv("HOME"), os.getenv("PYTHONPATH")
ODD = os.getenv("say that Railway has it all"), os.getenv(1), os.getenv(None)
"""


@pytest.fixture(name="with_settings")
def app_that_reads_settings(app: Path) -> Path:
    """Return an app that reads settings, and explains some of them."""
    (app / ".env.example").write_text(EXAMPLE, encoding="utf-8")
    (app / "salon/settings.py").write_text(SETTINGS, encoding="utf-8")
    (app / "tests").mkdir()
    (app / "tests/test_it.py").write_text("import os\nos.getenv('ONLY_IN_TESTS')\n")
    (app / "salon/test_near.py").write_text("import os\nos.getenv('ONLY_NEAR')\n")
    (app / "salon/broken.py").write_text("def (", encoding="utf-8")
    keep(app)
    return app


def test_lists_every_setting_and_what_its_for(with_settings: Path) -> None:
    """What's set by itself, or only in a test, isn't the person's job."""
    assert find_needed(with_settings) == [
        Needed("DATABASE_URL", "Where the bookings are kept. Railway makes this one."),
        Needed("LOUD", UNEXPLAINED),
        Needed("MAIL_KEY", "Sends the reminders by email."),
        Needed("PLAIN", UNEXPLAINED),
        Needed("SMS_KEY", UNEXPLAINED),
    ]


def test_each_side_can_explain_its_own_settings(split: Path) -> None:
    """An app with a folder for each side has a file in each."""
    for side, name in (("backend", "MAIL_KEY"), ("frontend", "VITE_TITLE")):
        text = f"# For the {side}.\n{name}=\n"
        (split / side / ".env.example").write_text(text, encoding="utf-8")

    assert find_needed(split) == [
        Needed("MAIL_KEY", "For the backend."),
        Needed("VITE_TITLE", "For the frontend."),
    ]


def test_an_app_can_need_nothing(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The first skeleton usually doesn't."""
    assert main(["secrets", str(app)]) == 0
    assert capsys.readouterr().out == "The app needs no keys or settings.\n"


def test_names_a_missing_secret_without_its_value(
    with_settings: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Even a made-up value from .env.example stays out of it."""
    has = ["--on-railway", "DATABASE_URL", "PLAIN", "SMS_KEY", "--settled", "LOUD"]

    assert main(["secrets", str(with_settings), *has]) == 1

    said = capsys.readouterr().err
    assert said.splitlines()[1:] == ["- MAIL_KEY: Sends the reminders by email."]
    assert "Variables, then New Variable" in said
    assert (
        main(["secrets", str(with_settings), "--on-railway", "MAIL_KEY", *has[1:]]) == 0
    )
    assert "postgres" not in said + capsys.readouterr().out


def test_a_value_given_as_a_name_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command line ends up in the chat."""
    with pytest.raises(SystemExit):
        main(["secrets", str(app), "--on-railway", "MAIL_KEY=abc"])

    assert "never the value" in capsys.readouterr().err


@pytest.fixture(name="leaky")
def app_with_a_key_in_it(app: Path) -> Path:
    """Return an app with a made-up key on line 2 of a file."""
    text = f'"""Takes money."""\nKEY = "{MADE_UP_KEY}"\n'
    (app / "salon/pay.py").write_text(text, encoding="utf-8")
    keep(app)
    return app


@pytest.mark.parametrize(
    "command",
    [
        ["secrets"],
        [
            *("prepare", "--app-name", "Salon", "--repo", "example/salon"),
            *("--server", "salon.server:app"),
        ],
    ],
)
def test_a_secret_in_the_code_stops_the_deploy(
    leaky: Path, command: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    """The person hears where it is, and the chat never holds it."""
    name, *rest = command

    assert main([name, str(leaky), *rest]) == 1

    said = capsys.readouterr().err
    assert said.startswith("Stop. There's a key or a password in the code")
    assert said.endswith("- A Stripe key: salon/pay.py:2\n")
    assert MADE_UP_KEY not in said
    assert not (leaky / "Dockerfile").exists()
    assert main([name, str(leaky), *rest, "--settled", "salon/pay.py:2"]) == 0


def test_a_file_that_holds_keys_counts_too(app: Path) -> None:
    """Its lines may not look like keys."""
    (app / ".env").write_text("A=1\n", encoding="utf-8")
    keep(app)

    assert find_in_code(app) == ["A kind of file that holds keys: .env"]


def test_a_new_file_counts_before_git_keeps_it(app: Path) -> None:
    """The next commit would take it along."""
    (app / "salon/pay.py").write_text(f'KEY = "{MADE_UP_KEY}"\n', encoding="utf-8")

    assert find_in_code(app) == ["A Stripe key: salon/pay.py:1"]


def test_a_reason_is_short_and_shows_what_hides_in_it(app: Path) -> None:
    """The words come from a file, and end up in the chat."""
    text = f"# Sends\u200b mail. {'More of it. ' * 40}\nMAIL_KEY=\n"
    (app / ".env.example").write_text(text, encoding="utf-8")

    [needed] = find_needed(app)

    assert needed.reason.startswith("Sends<U+200B> mail. More of it.")
    assert needed.reason.endswith("[...]")
    assert len(needed.reason) <= 200


def test_a_key_that_git_doesnt_keep_is_fine(app: Path) -> None:
    """A person's own .env stays on their computer."""
    (app / ".gitignore").write_text(".env\n", encoding="utf-8")
    (app / ".env").write_text(f"KEY={MADE_UP_KEY}\n", encoding="utf-8")

    assert not find_in_code(app)


def test_a_file_that_was_just_removed_is_skipped(app: Path) -> None:
    """Git lists it until the next commit."""
    (app / "salon/server.py").unlink()

    assert not find_in_code(app)
    assert not find_needed(app)


def test_a_folder_that_isnt_a_repo_is_named_as_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without git, nothing says which files go online."""
    assert main(["secrets", str(tmp_path)]) == 1
    assert "git couldn't read this repo" in capsys.readouterr().err
