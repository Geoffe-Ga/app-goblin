"""A key in a commit is caught before the push, and its value never shows."""

import os
import shutil
import subprocess  # nosec B404 - runs git in a folder made for the test
from pathlib import Path
from string import ascii_letters

import pytest
import safety
from goblin.safety.secrets import GitError, Line, Problem, find_secrets, scan

# Every key here is made up, and put together from pieces so that no scanner
# takes this file for a leak.
LETTERS = "".join(f"{letter}{n % 10}" for n, letter in enumerate(ascii_letters))[:40]
STRIPE = "sk_" + "test_" + LETTERS[:24]
GITHUB = "ghp" + "_" + LETTERS[:36]

SAMPLES = {
    "a GitHub token": GITHUB,
    "an AI service's key": "sk-" + "ant-api03-" + LETTERS,
    "an AWS key": "AKIA" + "Z7Y6X5W4V3U2T1SA",
    "a Google key": "AIza" + LETTERS[:35],
    "a Stripe key": STRIPE,
    "a Slack token": "xoxb-" + "1234567890-" + LETTERS[:24],
    "an npm token": "npm" + "_" + LETTERS[:36],
    "a PyPI token": "pypi-" + LETTERS + LETTERS,
    "a private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "a signed token": ".".join(["eyJ" + LETTERS[:20]] * 2 + [LETTERS[:20]]),
    "a password in an address": "postgres://app:" + LETTERS[:12] + "@db.host.net/app",
    "what looks like a key or a password": f'api_key = "{LETTERS[:20]}"',
}


class Repo:
    """A git repo made for one test."""

    def __init__(self, root: Path) -> None:
        """Start an empty repo with fixed settings."""
        self.root = root
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *arguments: str) -> str:
        """Run git with no settings from this computer."""
        fixed = {
            "PATH": os.environ["PATH"],
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        for who in ("AUTHOR", "COMMITTER"):
            fixed |= {
                f"GIT_{who}_NAME": "Goblin",
                f"GIT_{who}_EMAIL": "goblin@example.com",
                f"GIT_{who}_DATE": "2026-01-01T00:00:00Z",
            }
        result = subprocess.run(  # nosec B603 B607 - fixed command, test-only input
            ["git", *arguments],
            cwd=self.root,
            env=fixed,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()

    def commit(self, message: str = "Change", **files: str | None) -> str:
        """Commit files, each named by its key, with _ in place of a dot."""
        for key, text in files.items():
            path = self.root / key.replace("_", ".")
            if text is None:
                path.unlink()
            else:
                path.write_text(text, encoding="utf-8")
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", f"--message={message}")
        return self.git("rev-parse", "--short=7", "HEAD")

    def pushed(self) -> None:
        """Record that everything so far is on the remote."""
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")


@pytest.fixture(name="repo")
def made_repo(tmp_path: Path) -> Repo:
    """Return a repo whose first commit is already pushed."""
    repo = Repo(tmp_path)
    repo.commit(README_md="Hello\n")
    repo.pushed()
    return repo


def test_a_key_in_a_commit_is_caught_and_never_shown(repo: Repo) -> None:
    """The person learns what and where, and what to do."""
    commit = repo.commit(app_py=f"import stripe\n\nKEY = '{STRIPE}'\n")

    report = scan(repo.root)

    assert not report.passed
    assert report.text == (
        "Stop. Don't push yet.\n"
        f"- A Stripe key on line 3 of app.py, added in commit {commit}.\n"
        "Take it out of the commit and not only out of the file, because a push "
        "sends every commit. Keep it in the app's secret settings. If anyone "
        "else could have seen it, replace it as well."
    )


def test_nothing_to_find_passes(repo: Repo) -> None:
    """The answer says what was looked at, and promises no more than that."""
    repo.commit(app_py="import os\n\nKEY = os.environ['STRIPE_KEY']\n")

    report = scan(repo.root)

    assert report.passed
    assert report.text == (
        "No known kind of secret in the 1 commit that isn't on origin yet."
    )


@pytest.mark.parametrize("kind", SAMPLES)
def test_each_kind_of_secret_is_known(kind: str) -> None:
    """Each made-up key is found as its own kind."""
    assert [found.kind for found in find_secrets(f"x {SAMPLES[kind]} y")] == [kind]


@pytest.mark.parametrize(
    "line",
    [
        "api_key = " + "your-api-key-goes-here-123456",
        "API_KEY=${STRIPE_API_KEY_LIVE_2024}",
        'token = os.environ["GITHUB_TOKEN_2"]',
        "password: correct-horse-battery-staple",
        "token = settings_for_version_2_of_the_app",
        "AWS_KEY=AKIAIOSFODNN7" + "EXAMPLE",
        "postgres://app:" + "password@localhost/app",
        "postgres://user:${DB_PASSWORD}@db.host.net/app",
        "uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
        "The token count is 12345678901234567890.",
    ],
)
def test_stand_ins_and_names_are_left_alone(line: str) -> None:
    """A check that cries wolf gets switched off."""
    assert not list(find_secrets(line))


def test_a_key_added_and_removed_again_still_goes_out(repo: Repo) -> None:
    """A push sends the commit in the middle too."""
    commit = repo.commit(app_py=f"KEY = '{STRIPE}'\n")
    repo.commit(app_py="KEY = None\n")

    report = scan(repo.root)

    assert f"line 1 of app.py, added in commit {commit}." in report.text
    assert "already" not in report.text


def test_a_key_that_already_leaked_is_replaced_first(repo: Repo) -> None:
    """Deleting it doesn't take it back, so that isn't the first step."""
    repo.commit(app_py=f"import os\nKEY = '{GITHUB}'\n")
    repo.pushed()
    commit = repo.commit(app_py="import os\n")

    report = scan(repo.root)

    assert not report.passed
    assert report.text == (
        "Stop. Don't push yet.\n"
        f"- A GitHub token on line 2 of app.py, removed in commit {commit}. "
        "It's already on origin.\n"
        "Replace it first: make a new one where it came from, and turn the old "
        "one off. Until then it works for anyone who saw it. Tidying up the code "
        "and its history comes second."
    )


def test_a_leaked_key_that_moves_is_still_a_leaked_key(repo: Repo) -> None:
    """The advice to replace it wins over the advice to keep it back."""
    repo.commit(app_py=f"KEY = '{GITHUB}'\n")
    repo.pushed()
    repo.commit(app_py=None, new_py=f"KEY = '{GITHUB}'\n")

    text = scan(repo.root).text

    assert text.count("It's already on origin.") == 2
    assert "Replace it first" in text
    assert "Take it out of the commit" not in text


def test_a_message_can_leak_too(repo: Repo) -> None:
    """The words of a commit are pushed with it."""
    commit = repo.commit(message=f"Try it\n\nwith {GITHUB}")

    text = scan(repo.root).text

    assert f"- A GitHub token in the message of commit {commit}.\n" in text


def test_a_merge_can_leak_too(repo: Repo) -> None:
    """A key typed while settling a conflict is in no other commit."""
    repo.git("switch", "--quiet", "--create=side")
    repo.commit(app_py="KEY = 1\n")
    repo.git("switch", "--quiet", "main")
    repo.commit(app_py="KEY = 2\n")
    with pytest.raises(subprocess.CalledProcessError):
        repo.git("merge", "side")
    commit = repo.commit(app_py=f"KEY = '{STRIPE}'\n")

    assert f"A Stripe key on line 1 of app.py, added in commit {commit}." in (
        scan(repo.root).text
    )


def test_a_file_that_git_calls_binary_is_read(repo: Repo) -> None:
    """A setting in the repo can't hide a file from the check."""
    repo.commit(_gitattributes="*.dat -diff\n", keys_dat=f"\0\n{STRIPE}\n")

    assert "A Stripe key on line 2 of keys.dat" in scan(repo.root).text


def test_git_settings_do_not_hide_a_key(repo: Repo) -> None:
    """People set git up in many ways, and the check reads the same thing."""
    settings = {
        "color.ui": "always",
        "diff.interHunkContext": "9",
        "diff.mnemonicPrefix": "true",
        "diff.noprefix": "true",
        "diff.relative": "true",
        "log.showSignature": "true",
    }
    for name, value in settings.items():
        repo.git("config", name, value)
    (repo.root / "sub").mkdir()
    lines = [f"{number}\n" for number in range(9)]
    repo.commit(app_py="".join(lines))
    lines[1] = lines[5] = "changed\n"
    lines[7] = f"{STRIPE}\n"
    commit = repo.commit(app_py="".join(lines))

    report = scan(repo.root / "sub")

    assert f"- A Stripe key on line 8 of app.py, added in commit {commit}.\n" in (
        report.text
    )


def test_lines_that_look_like_a_diff_do_not_confuse_it(repo: Repo) -> None:
    """The place stays right when a file holds a diff of its own."""
    repo.commit(a_diff=f"++ b/other.py\n@@ -1 +1 @@\n-- a/x\n{STRIPE}\n")

    assert "A Stripe key on line 4 of a.diff" in scan(repo.root).text


@pytest.mark.parametrize(
    "name", [".env", ".env.local", "id_rsa", "site.p12", "app/release.keystore"]
)
def test_files_that_hold_keys_stay_home(repo: Repo, name: str) -> None:
    """Passwords have no shape, so the file's name gives it away."""
    path = repo.root / name
    path.parent.mkdir(exist_ok=True)
    path.write_text("PASSWORD=rex\n", encoding="utf-8")
    commit = repo.commit()

    assert f"- {name} is a kind of file that holds keys, added in commit {commit}." in (
        scan(repo.root).text
    )


@pytest.mark.parametrize("name", [".env.example", ".env.sample", ".env.template"])
def test_an_example_of_settings_may_go(repo: Repo, name: str) -> None:
    """These files exist to be shared."""
    (repo.root / name).write_text("PASSWORD=\n", encoding="utf-8")
    repo.commit()

    assert scan(repo.root).passed


def test_taking_a_key_file_away_says_it_leaked(repo: Repo) -> None:
    """The file was on the remote, so everything in it has to be replaced."""
    (repo.root / ".env").write_text("PASSWORD=rex\n", encoding="utf-8")
    repo.commit()
    repo.pushed()
    (repo.root / ".env").unlink()
    commit = repo.commit()

    text = scan(repo.root).text

    assert f"removed in commit {commit}. It's already on origin." in text
    assert "Replace it first" in text


def test_a_key_in_a_name_is_not_shown(repo: Repo) -> None:
    """The place is printed, so it can't hold the value either."""
    (repo.root / f"{GITHUB}.txt").write_text(GITHUB, encoding="utf-8")
    repo.commit()

    text = scan(repo.root).text

    assert "A GitHub token on line 1 of (hidden).txt" in text
    assert GITHUB not in text


def test_the_first_push_checks_everything(tmp_path: Path) -> None:
    """With nothing on the remote, every commit is about to go out."""
    repo = Repo(tmp_path)
    repo.commit(app_py=f"KEY = '{STRIPE}'\n")
    repo.commit(app_py=None)

    assert not scan(repo.root).passed


def test_what_is_pushed_already_is_not_reported_again(repo: Repo) -> None:
    """Only what's about to leave is checked."""
    repo.commit(app_py=f"KEY = '{STRIPE}'\n")
    repo.pushed()

    report = scan(repo.root)

    assert report.passed
    assert "Nothing to push" in report.text


def test_another_remote_does_not_count(repo: Repo) -> None:
    """A key on a private remote hasn't been on this one."""
    repo.commit(app_py=f"KEY = '{STRIPE}'\n")
    repo.git("update-ref", "refs/remotes/private/main", "HEAD")

    assert not scan(repo.root).passed
    assert scan(repo.root, remote="private").passed


def test_a_place_the_person_settled_is_skipped(repo: Repo) -> None:
    """One place at a time, so a second key can't hide behind the first."""
    commit = repo.commit(app_py=f"A = '{STRIPE}'\nB = '{GITHUB}'\n")
    first, second = f"{commit}:app.py:1", f"{commit}:app.py:2"

    text = scan(repo.root, settled=frozenset({first})).text

    assert "Stripe" not in text
    assert "A GitHub token on line 2" in text
    assert scan(repo.root, settled=frozenset({first, second})).passed


@pytest.mark.parametrize("name", ["é.py", "日本.py", "my notes.py", 'say "hi".py'])
def test_a_file_goes_by_its_own_name(repo: Repo, name: str) -> None:
    """The place that's printed is one the person knows, and can settle."""
    (repo.root / name).write_text(f"KEY = '{STRIPE}'\n", encoding="utf-8")
    commit = repo.commit()

    text = scan(repo.root).text
    printed = name.replace('"', '\\"')

    assert f"- A Stripe key on line 1 of {printed}, added in" in text
    assert scan(repo.root, settled=frozenset({f"{commit}:{printed}:1"})).passed


def test_a_name_that_hides_something_shows_it(repo: Repo) -> None:
    """A name can't turn the words around it back to front."""
    (repo.root / "a\u202eyp.py").write_text(f"KEY = '{STRIPE}'\n", encoding="utf-8")
    commit = repo.commit()

    assert "\u202e" not in scan(repo.root).text
    assert scan(repo.root, settled=frozenset({f"{commit}:a<U+202E>yp.py:1"})).passed


def test_each_secret_on_a_line_is_settled_by_itself(repo: Repo) -> None:
    """A yes to the first one isn't a yes to the second."""
    commit = repo.commit(app_py=f"KEYS = '{STRIPE}', '{GITHUB}'\n")
    first, second = f"{commit}:app.py:1", f"{commit}:app.py:1#2"

    both = scan(repo.root).text
    left = scan(repo.root, settled=frozenset({first})).text

    assert f"- A Stripe key on line 1 of app.py, added in commit {commit}.\n" in both
    assert "Stripe" not in left
    assert (
        f"- A GitHub token, number 2 on line 1 of app.py, added in commit {commit}.\n"
    ) in left
    assert not scan(repo.root, settled=frozenset({second})).passed
    assert scan(repo.root, settled=frozenset({first, second})).passed


def test_a_secret_that_is_twice_on_a_line_is_one_secret(repo: Repo) -> None:
    """The same value needs one answer."""
    commit = repo.commit(app_py=f"KEYS = '{STRIPE}', '{STRIPE}'\n")

    assert scan(repo.root).text.count("A Stripe key") == 1
    assert scan(repo.root, settled=frozenset({f"{commit}:app.py:1"})).passed


def test_each_secret_in_a_message_is_settled_by_itself(repo: Repo) -> None:
    """A message can hold two as well."""
    commit = repo.commit(message=f"Try {STRIPE} and {GITHUB}")

    text = scan(repo.root, settled=frozenset({commit})).text

    assert f"- A GitHub token, number 2 in the message of commit {commit}.\n" in text
    assert "Stripe" not in text
    assert scan(repo.root, settled=frozenset({commit, f"{commit}#2"})).passed


def test_settling_one_place_says_nothing_about_a_later_key(repo: Repo) -> None:
    """The same line of the same file can hold a new key tomorrow."""
    commit = repo.commit(app_py=f"KEY = '{STRIPE}'\n")
    later = repo.commit(app_py=f"KEY = '{GITHUB}'\n")
    settled = frozenset({f"{commit}:app.py:1", f"{later}^:app.py:1"})

    text = scan(repo.root, settled=settled).text

    assert "Stripe" not in text
    assert f"- A GitHub token on line 1 of app.py, added in commit {later}.\n" in text


def test_a_leaked_key_can_be_settled_once_it_is_replaced(repo: Repo) -> None:
    """Without this, the commit that removes it could never be pushed."""
    repo.commit(app_py=f"KEY = '{GITHUB}'\n", _env="PASSWORD=rex\n")
    repo.pushed()
    commit = repo.commit(app_py="KEY = None\n", _env=None)
    settled = frozenset({f"{commit}^:app.py:1", f"{commit}^:.env"})

    assert scan(repo.root, settled=settled).passed


def test_a_huge_line_is_read_in_no_time() -> None:
    """The start of a long value is enough to judge it."""
    (found,) = find_secrets("token=" + LETTERS * 10_000)

    assert len(found.value) == 200


def test_a_value_does_not_show_in_an_error() -> None:
    """A crash prints what it was working on, so the value stays out of it."""
    (found,) = find_secrets(STRIPE)

    assert STRIPE not in repr(found)
    assert STRIPE not in repr(Line("c", "app.py", 1, added=True, text=STRIPE))
    assert STRIPE not in repr(Problem("p", "s", "c", added=True, value=STRIPE))


def test_a_file_without_a_last_line_break_is_read(repo: Repo) -> None:
    """Git adds a remark of its own there, and it isn't part of the file."""
    repo.commit(app_py="KEY = 1")
    repo.commit(app_py=f"KEY = '{STRIPE}'")

    assert "A Stripe key on line 1 of app.py" in scan(repo.root).text


def test_without_git_nothing_was_checked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The person hears what's missing."""
    monkeypatch.setattr(shutil, "which", lambda _: None)

    with pytest.raises(GitError, match="git isn't installed"):
        scan(tmp_path)


def pretend_git(folder: Path, version: str) -> None:
    """Put a git in a folder that knows its version and nothing else."""
    program = folder / "git"
    program.write_text(
        f'#!/bin/sh\n[ "$1" = version ] && echo "git version {version}" || exit 129\n',
        encoding="utf-8",
    )
    program.chmod(0o755)


@pytest.mark.parametrize("version", ["2.35.9", "2.9.1", "1.99.0"])
def test_an_old_git_is_named_as_the_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, version: str
) -> None:
    """The repo is fine, so the answer doesn't blame it."""
    pretend_git(tmp_path, version)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")

    with pytest.raises(GitError) as caught:
        scan(tmp_path)

    assert str(caught.value) == (
        f"This is git {version.rpartition('.')[0]}, and the check needs 2.36 or newer"
    )


@pytest.mark.parametrize("version", ["2.36.0", "2.50.1 (Apple Git-155)", "3.0.0", "?"])
def test_a_newer_git_is_not_blamed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, version: str
) -> None:
    """Something else went wrong, and a new git wouldn't help."""
    pretend_git(tmp_path, version)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")

    with pytest.raises(GitError, match=r"^git couldn't read this repo$"):
        scan(tmp_path)


def test_the_help_says_to_fetch_first(capsys: pytest.CaptureFixture[str]) -> None:
    """An old fetch makes pushed commits look new."""
    with pytest.raises(SystemExit):
        safety.main(["secrets", "--help"])

    text = " ".join(capsys.readouterr().out.split())
    assert "If it lists commits that are pushed already, run git fetch first." in text


def test_a_folder_that_is_no_repo_is_not_a_yes(tmp_path: Path) -> None:
    """When git can't answer, nothing was checked."""
    with pytest.raises(GitError):
        scan(tmp_path / "nowhere")


@pytest.mark.parametrize(
    "text, code", [("KEY = 1\n", 0), (f"KEY = '{STRIPE}'\n", 1)], ids=["fine", "key"]
)
def test_the_command_answers_with_its_exit_code(
    repo: Repo, capsys: pytest.CaptureFixture[str], text: str, code: int
) -> None:
    """A script can stop a push on the answer."""
    repo.commit(app_py=text)

    assert safety.main(["secrets", "--repo", str(repo.root)]) == code
    assert STRIPE not in capsys.readouterr().out


def test_the_command_takes_settled_places(repo: Repo) -> None:
    """The person's word reaches the check."""
    commit = repo.commit(app_py=f"A = '{STRIPE}'\nB = '{GITHUB}'\n")
    places = f"--settled {commit}:app.py:1 --settled {commit}:app.py:2"
    words = f"secrets --repo {repo.root} {places}"

    assert safety.main(words.split()) == 0


def test_the_command_says_when_it_could_not_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Not checked is its own answer."""
    assert safety.main(["secrets", "--repo", str(tmp_path / "nowhere")]) == 3
    assert "Not checked, so don't push yet." in capsys.readouterr().err
