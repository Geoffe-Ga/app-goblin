"""A web app gets what it needs to run on Railway, or hears what's missing."""

import os
import re
import subprocess  # nosec B404 - runs the sample app's own tests
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from deploy import main
from goblin.deploy.prepare import (
    CannotPrepareError,
    Settings,
    find_gaps,
    prepare,
    render,
)

SALON = Settings("Sample salon", "example/sample-salon", "salon.server:app")
FILES = [
    "Dockerfile",
    ".dockerignore",
    ".railway/railway.ts",
    "salon/online.py",
    "salon/stage.py",
    "tests/test_online.py",
]
ARGUMENTS = [
    *("--app-name", SALON.app_name),
    *("--repo", SALON.repo),
    *("--server", SALON.server),
]


def test_writes_every_file_with_no_blank_left(app: Path) -> None:
    """A blank that stays would only show up on the first deploy."""
    assert prepare(app, SALON) == FILES

    for name in FILES:
        assert not re.search(r"__[A-Z_]+__", (app / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize(("layout", "home"), [("app", "."), ("split", "backend")])
def test_the_apps_own_tests_pass_with_the_new_files(
    request: pytest.FixtureRequest, layout: str, home: str
) -> None:
    """They ask for the health check and a page, so this tries what goes online."""
    app = request.getfixturevalue(layout)
    prepare(app, SALON)

    ran = subprocess.run(  # nosec B603 - this Python, on a copy of the sample app
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
        cwd=app / home,
        env=os.environ | {"PYTHONPATH": str(app / home)},
        capture_output=True,
        text=True,
        check=False,
    )

    assert ran.returncode == 0, ran.stdout + ran.stderr


def test_an_app_can_have_a_folder_for_each_side(split: Path) -> None:
    """The container looks the same inside, so the server finds the pages."""
    assert prepare(split, SALON) == [
        "Dockerfile",
        ".dockerignore",
        ".railway/railway.ts",
        "backend/salon/online.py",
        "backend/salon/stage.py",
        "backend/tests/test_online.py",
    ]

    dockerfile = (split / "Dockerfile").read_text(encoding="utf-8")
    for line in (
        "WORKDIR /build/frontend/",
        "COPY frontend/package.json frontend/package-lock.json ./",
        "COPY backend/requirements.txt ./",
        "COPY backend/salon ./salon",
        "COPY --from=pages /build/frontend/dist ./dist",
    ):
        assert f"{line}\n" in dockerfile
    kept_out = (split / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert {"frontend/dist", "frontend/coverage", "backend/tests"} <= {*kept_out}


def test_names_the_folder_of_what_is_missing(split: Path) -> None:
    """The person has to know which side to look at."""
    (split / "backend/requirements.txt").write_text("fastapi\n", encoding="utf-8")
    (split / "frontend/package-lock.json").unlink()

    with pytest.raises(CannotPrepareError) as refused:
        prepare(split, SALON)

    assert str(refused.value).splitlines() == [
        "There's no frontend/package-lock.json.",
        "No line of backend/requirements.txt starts with uvicorn, which runs the "
        "server.",
    ]


def test_never_guesses_between_two_folders(split: Path) -> None:
    """A folder for the docs doesn't count, because it's never the app."""
    for folder in ("docs", "tools"):
        (split / folder).mkdir()
        (split / folder / "requirements.txt").touch()

    with pytest.raises(CannotPrepareError, match="backend/, tools/") as refused:
        prepare(split, SALON)

    assert "docs" not in str(refused.value)
    assert not (split / "Dockerfile").exists()


def test_the_container_runs_the_app_on_railways_port_and_not_as_root() -> None:
    """Railway picks the port, and a break-in would get as little as possible."""
    dockerfile = render(SALON)["Dockerfile"]

    assert "uvicorn salon.online:app --host 0.0.0.0 --port ${PORT:-8000}" in dockerfile
    assert dockerfile.index("USER app") < dockerfile.index("CMD")
    assert "COPY salon ./salon" in dockerfile


def test_no_kind_of_key_file_gets_into_the_container() -> None:
    """A .env file beside the code would be copied along with it."""
    kept_out = render(SALON)[".dockerignore"].splitlines()

    assert {".*", "**/.env", "**/.env.*", "**/*.pem", "**/*.key"} <= {*kept_out}
    assert not [line for line in kept_out if line.startswith("!")]


def test_the_settings_check_health_and_leave_keys_alone() -> None:
    """With variables managed, applying the file would remove the person's keys."""
    settings = Settings("Pet Pals", "example/pets", "pets.web.main:api", "trunk")

    files = render(settings)

    railway = files[".railway/railway.ts"]
    assert 'github("example/pets", { branch: "trunk" })' in railway
    assert 'project("Pet Pals", {' in railway
    assert 'healthcheck: "/health",' in railway
    assert "variables: { managed: false }," in railway
    assert "from pets.web.main import api as server" in files["pets/online.py"]


def test_writes_no_settings_file_that_railway_has_retired() -> None:
    """Railway stops reading railway.json and railway.toml on January 1, 2027."""
    assert not {"railway.json", "railway.toml"} & {*render(SALON)}


def test_a_second_run_changes_nothing(app: Path) -> None:
    """It's safe to run again after a cut-off session."""
    prepare(app, SALON)

    assert not prepare(app, SALON)


def test_never_writes_over_someones_file_without_being_told(app: Path) -> None:
    """The person's own Dockerfile may hold something that this one lacks."""
    (app / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")

    with pytest.raises(CannotPrepareError, match=r"different: Dockerfile\."):
        prepare(app, SALON)

    assert (app / "Dockerfile").read_text(encoding="utf-8") == "FROM scratch\n"
    assert not (app / "salon/online.py").exists()
    assert prepare(app, SALON, replace=True) == FILES


def test_never_writes_through_a_link(app: Path, tmp_path: Path) -> None:
    """A repo can hold a link that leads anywhere on this computer."""
    (app / ".railway").symlink_to(tmp_path)

    with pytest.raises(CannotPrepareError, match="behind a link"):
        prepare(app, SALON)

    assert not (tmp_path / "railway.ts").exists()


def write(name: str, text: str) -> Callable[[Path], object]:
    """Return a change that puts this text in a file of the app."""
    return lambda app: (app / name).write_text(text, encoding="utf-8")


def remove(name: str) -> Callable[[Path], object]:
    """Return a change that takes a file away."""
    return lambda app: (app / name).unlink()


@pytest.mark.parametrize(
    ("change", "gaps"),
    [
        (remove("package-lock.json"), ["There's no package-lock.json."]),
        (remove("package.json"), ["There's no package.json."]),
        (remove("requirements.txt"), ["There's no requirements.txt."]),
        (remove("salon/server.py"), ["There's no salon.server to run."]),
        (write("package.json", '{"scripts": {}}'), ['no "build" script']),
        (write("package.json", "[]"), ['no "build" script']),
        (write("package.json", "{"), ['no "build" script']),
        (
            write("requirements.txt", "uvicorn-worker\nfastapi-users\n"),
            ["starts with uvicorn", "starts with fastapi or starlette"],
        ),
        (
            write("salon/server.py", "app = None\n"),
            ["No Python file in salon has"],
        ),
    ],
)
def test_names_what_the_container_would_miss(
    app: Path, change: Callable[[Path], object], gaps: list[str]
) -> None:
    """Finding out here is quicker than a build that fails on Railway."""
    change(app)

    found = [*find_gaps(app, SALON)]

    assert len(found) == len(gaps)
    assert all(gap in line for gap, line in zip(gaps, found, strict=True))
    with pytest.raises(CannotPrepareError):
        prepare(app, SALON)
    assert not (app / "Dockerfile").exists()


@pytest.mark.parametrize("listed", ["fastapi[standard]>=0.140", "FastAPI\nUvicorn"])
def test_knows_the_ways_to_list_the_servers_packages(app: Path, listed: str) -> None:
    """FastAPI brings uvicorn along when it's asked to."""
    write("requirements.txt", listed)(app)

    assert not [*find_gaps(app, SALON)]


def test_finds_a_server_that_is_a_folder(app: Path) -> None:
    """A bigger server is a package and not one file."""
    (app / "salon/web").mkdir()
    (app / "salon/server.py").rename(app / "salon/web/__init__.py")

    settings = Settings(SALON.app_name, SALON.repo, "salon.web:app")

    assert not [*find_gaps(app, settings)]


@pytest.mark.parametrize(
    ("app_name", "server", "branch"),
    [
        ('Salon", {', "salon.server:app", "main"),
        ("", "salon.server:app", "main"),
        ("Salon", "salon:app", "main"),
        ("Salon", "../salon.server:app", "main"),
        ("Salon", "salon.server:app; rm", "main"),
        ("Salon", "salon.server:app", 'main" }'),
    ],
)
def test_refuses_a_value_that_could_change_a_files_meaning(
    app_name: str, server: str, branch: str
) -> None:
    """These values end up inside code and a shell command."""
    with pytest.raises(CannotPrepareError):
        Settings(app_name, SALON.repo, server, branch)


def test_the_command_says_what_it_wrote_and_what_comes_next(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The goblin passes this on."""
    assert main(["prepare", str(app), *ARGUMENTS]) == 0
    assert capsys.readouterr().out.splitlines() == [
        *(f"Wrote {name}" for name in FILES),
        "Run the app's own checks, then send these files in a pull request.",
    ]

    assert main(["prepare", str(app), *ARGUMENTS]) == 0
    assert "already has every file" in capsys.readouterr().out


def test_the_command_says_why_nothing_was_written(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every gap shows at once, so the person fixes them in one go."""
    (app / "package-lock.json").unlink()
    (app / "requirements.txt").unlink()

    assert main(["prepare", str(app), *ARGUMENTS]) == 1

    assert capsys.readouterr().err == (
        "Nothing was written. There's no requirements.txt.\n"
        "There's no package-lock.json.\n"
    )


def test_a_write_that_fails_halfway_isnt_called_nothing(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Some files may be there already, and a second run adds the rest."""
    (app / ".railway").write_text("in the way", encoding="utf-8")

    assert main(["prepare", str(app), *ARGUMENTS]) == 1

    assert "stopped before it was done" in capsys.readouterr().err
