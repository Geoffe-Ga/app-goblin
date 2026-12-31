"""The container starts this server, and keeps nobody's address."""

import json
import re
from importlib import import_module
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[2]


def start_command() -> str:
    """Read the shell command that the container runs."""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    (line,) = re.findall(r"^CMD (.+)$", dockerfile, flags=re.MULTILINE)
    shell, flag, command = json.loads(line)
    assert (shell, flag) == ("sh", "-c")
    return str(command)


def test_starts_the_app_that_the_tests_cover() -> None:
    """A renamed function fails here, and not first on the host."""
    module, factory = re.findall(r"--factory (\S+):(\S+)", start_command())[0]

    assert callable(getattr(import_module(module), factory))


def test_keeps_no_access_log_and_listens_where_the_host_says() -> None:
    """The log would hold callers' addresses, and Railway picks the port."""
    command = start_command()

    assert "--no-access-log" in command
    assert "--host 0.0.0.0 --port ${PORT:-8000}" in command


def test_does_not_run_as_root() -> None:
    """A break-in would get as little as possible."""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert re.findall(r"^USER (\S+)$", dockerfile, flags=re.MULTILINE) == ["goblin"]


def test_two_builds_of_one_commit_start_from_the_same_image() -> None:
    """A tag can point to another image tomorrow, and a digest can't."""
    files = sorted(ROOT.glob("Dockerfile*"))
    images = [
        re.findall(r"^FROM (\S+)", each.read_text(encoding="utf-8"), re.MULTILINE)
        for each in files
    ]

    assert [each.name for each in files] == ["Dockerfile", "Dockerfile.drains"]
    assert images[0] == images[1]
    assert re.fullmatch(r"\S+:\S+@sha256:[0-9a-f]{64}", *images[0])


def test_the_pinned_images_are_kept_up_to_date() -> None:
    """A pin that nobody moves keeps every security hole it has.

    Dependabot takes every file in the folder with `dockerfile` in its name.
    """
    settings = yaml.safe_load((ROOT / ".github/dependabot.yml").read_text("utf-8"))

    watched = {
        (each["package-ecosystem"], each["directory"]) for each in settings["updates"]
    }
    assert ("docker", "/") in watched


def test_the_images_stay_on_a_python_that_the_tests_run_on() -> None:
    """Dependabot would offer the newest Python, and no check here would run on it."""
    [image] = re.findall(
        r"^FROM python:(\d+\.\d+)", (ROOT / "Dockerfile").read_text(), re.MULTILINE
    )
    ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text("utf-8"))
    tested = [
        version
        for job in ci["jobs"].values()
        for version in job.get("strategy", {})
        .get("matrix", {})
        .get("python-version", [])
    ]
    assert image in tested

    settings = yaml.safe_load((ROOT / ".github/dependabot.yml").read_text("utf-8"))
    [docker] = [
        each for each in settings["updates"] if each["package-ecosystem"] == "docker"
    ]
    [held] = docker["ignore"]
    assert held["dependency-name"] == "python"
    assert set(held["update-types"]) == {
        "version-update:semver-major",
        "version-update:semver-minor",
    }
