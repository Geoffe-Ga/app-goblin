"""Two apps, and for each a brief that the slider's real page wrote.

The choir's app is new, and the kiln club's is half built. To record a brief again:
make the page with spec.py and the slider's build.py, open it, move the sliders and
write the notes that are in the brief, and save what gets copied. Put {version} where
the spec's version stands.
"""

import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
import scope
import spec
from goblin.spec.data import read_spec

HERE = Path(__file__).parent


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app whose full spec was written."""
    folder = tmp_path / "choir"
    (folder / "docs/goblin").mkdir(parents=True)
    shutil.copy(HERE / "spec.json", folder / "docs/goblin")
    assert spec.main(["write", "--folder", str(folder)]) == 0
    return folder


@pytest.fixture(name="brief")
def read_brief_file(app: Path) -> str:
    """Return what the person pastes back."""
    kept = HERE / "brief.md"
    return kept.read_text(encoding="utf-8").replace("{version}", read_spec(app).version)


def drop_line(brief: str) -> str:
    """Return a brief like the page wrote before it had a line of data."""
    return re.sub(r"<!-- choices .* -->\n", "", brief, count=1)


def find_line(brief: str) -> str:
    """Return only the line of data."""
    return brief.splitlines()[1]


def page(app: Path, name: str) -> str:
    """Return one of the app's planning files."""
    return (app / "docs/goblin" / name).read_text(encoding="utf-8")


def data(app: Path, name: str) -> Any:
    """Return one of the app's files that hold data."""
    return json.loads(page(app, name))


def change(app: Path, feature: str, size: str) -> int:
    """Set one feature to another size."""
    command = ["change", "--folder", str(app), "--feature", feature, "--size", size]
    return scope.main(command)


def apply(app: Path, text: str) -> int:
    """Save a pasted brief."""
    path = app.parent / "brief.md"
    path.write_text(text, encoding="utf-8")
    return scope.main(["apply", "--folder", str(app), "--brief", str(path)])
