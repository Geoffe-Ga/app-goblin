"""A made-up salon's app, the way repo setup and the first issue leave one."""

import shutil
import subprocess  # nosec B404 - git is what keeps an app's files
from pathlib import Path

import pytest

SAMPLE = Path(__file__).parent / "sample_app"


def keep(app: Path) -> None:
    """Let git keep every file that's in an app now."""
    for words in (["init", "--quiet"], ["add", "--all", "--force"]):
        subprocess.run(  # nosec B603 B607 - fixed commands on a test's own folder
            ["git", "-C", str(app), *words], check=True
        )


@pytest.fixture(name="app")
def copy_sample_app(tmp_path: Path) -> Path:
    """Return a copy of the sample app that a test can change."""
    app = Path(shutil.copytree(SAMPLE, tmp_path / "app"))
    keep(app)
    return app


@pytest.fixture(name="split")
def give_each_side_a_folder(app: Path) -> Path:
    """Return the same app, with a folder for the server and one for the pages."""
    for folder, names in (
        ("backend", ("requirements.txt", "salon")),
        ("frontend", ("package.json", "package-lock.json", "index.html", "src")),
    ):
        (app / folder).mkdir()
        for name in names:
            (app / name).rename(app / folder / name)
    (app / "tsconfig.json").rename(app / "frontend/tsconfig.json")
    keep(app)
    return app
