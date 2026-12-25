"""The file that's worst to change comes first, with the numbers that say so."""

from pathlib import Path

import pytest
import rescue_refactor
from goblin.rescue.files import read_app
from goblin.rescue.refactor.ranking import Ranking, count_commits, rank
from goblin.rescue.refactor.uses import count_dependents

from tests.rescue.sample import ANSWERS, commit, git


def tangle(ways: int, name: str = "go") -> str:
    """Write a Python function with this many ways through it."""
    return f"def {name}(a):\n" + "    if a: pass\n" * (ways - 1)


def write(folder: Path, **files: str) -> None:
    """Write files into an app. In a name, __ stands for a / and _py for .py."""
    for name, text in files.items():
        path = folder / name.replace("__", "/").replace("_", ".")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def rank_folder(folder: Path) -> Ranking:
    """Rank the files in a folder."""
    return rank(folder, read_app(folder))


@pytest.fixture(name="club")
def start_repo(tmp_path: Path) -> Path:
    """Return an empty repo."""
    git(tmp_path, "init", "--quiet", "--initial-branch=main")
    return tmp_path


def test_the_planted_tangle_comes_first_with_its_numbers(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """This is what the sample app is for."""
    planted = ANSWERS["tangled_code"][0]

    assert rescue_refactor.main(["rank", "--app", str(app)]) == 0

    page = capsys.readouterr().out
    assert f"\n1. {planted['file']}: 75 points\n" in page
    line = f"   - {planted['function']}, line 18: 31 ways through it."
    assert f"{line} Up to 10 is easy to follow.\n" in page
    assert "It changed in 1 commit. No other file depends on it.\n" in page
    assert "In 2 more files, nothing is over 10.\n" in page


def test_all_three_numbers_decide_the_order(club: Path) -> None:
    """The most tangled file can wait when nobody touches it."""
    write(club, old_py=tangle(21), core_py=tangle(20), page_py="import core")
    commit(club, "Begin")
    for number in range(3):
        write(club, core_py=tangle(20) + f"# {number}\n")
        commit(club, "Change it again")

    found = rank_folder(club)

    assert [(each.path, each.points) for each in found.tangles] == [
        # 50 times 10 / 11 for the tangle, and 25 for each of the others.
        ("core.py", 95),
        # 50 for the tangle, and a fourth of the changes.
        ("old.py", 56),
    ]
    assert [(each.commits, each.dependents) for each in found.tangles] == [
        (4, 1),
        (1, 0),
    ]


def test_a_file_shows_its_worst_function_first(club: Path) -> None:
    """The easy ones don't take up room, and they don't count."""
    text = tangle(12, "one") + tangle(14, "two") + tangle(10, "three")
    write(club, app_py=text)

    first = rank_folder(club).tangles[0]

    assert [each.name for each in first.functions] == ["two", "one"]
    assert first.over == 6


def test_files_with_the_same_numbers_always_come_in_the_same_order(club: Path) -> None:
    """Two runs that differ would make two different plans."""
    write(club, b_py=tangle(12), a_py=tangle(12), c_py=tangle(12))

    assert [each.path for each in rank_folder(club).tangles] == ["a.py", "b.py", "c.py"]


def test_an_app_with_nothing_to_untangle_says_so(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """And it doesn't sound like praise for the whole app."""
    write(club, app_py=tangle(10))
    commit(club, "Begin")

    assert rescue_refactor.main(["rank", "--app", str(club)]) == 0

    assert capsys.readouterr().out == (
        "Nothing in the 1 file is over 10, so there's nothing to untangle. That's "
        "good news, and it says nothing about whether the app is safe.\n"
    )


def test_without_a_history_the_other_numbers_still_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder inside someone else's repo must not count that one's commits."""
    git(tmp_path, "init", "--quiet", "--initial-branch=main")
    inside = tmp_path / "app"
    write(inside, app_py=tangle(12), page_py="import app", other_py="import app")
    commit(tmp_path, "Not the app's history")

    assert rescue_refactor.main(["rank", "--app", str(inside)]) == 0

    page = capsys.readouterr().out
    assert "1. app.py: 75 points\n" in page
    assert "   - 2 other files can break when it does.\n" in page
    assert "commit" not in page
    assert (
        "Not counted:\n- How often each file changed. There's no history here that git "
        "can read.\n" in page
    )


def test_a_new_repo_with_no_commit_has_no_history(club: Path) -> None:
    """Git fails there, and the ranking doesn't."""
    assert count_commits(club) is None


def test_a_file_whose_uses_cant_be_followed_says_nothing_about_them(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A made-up zero would call it safe to break."""
    branches = "  if a { go() }\n" * 11
    write(club, main_go=f"func run(a bool) {{\n{branches}}}\n")
    commit(club, "Begin")

    rescue_refactor.main(["rank", "--app", str(club)])

    page = capsys.readouterr().out
    line = "   - It changed in 1 commit. What depends on it wasn't looked up.\n"
    assert line in page


def test_an_app_without_code_and_a_folder_that_isnt_there(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Neither one reads as an app that's in good order."""
    assert rescue_refactor.main(["rank", "--app", str(tmp_path)]) == 0
    assert "There's no code here that can be counted." in capsys.readouterr().out

    missing = tmp_path / "missing"
    assert rescue_refactor.main(["rank", "--app", str(missing)]) == 1
    assert f"{missing}: No such file" in capsys.readouterr().err


# What depends on a file


def test_follows_python_imports_through_other_files() -> None:
    """What breaks isn't only what names the file."""
    texts = {
        "server/main.py": "import json\nfrom server.shop import cart\nimport tools.log",
        "server/shop/__init__.py": "",
        "server/shop/cart.py": "from ..money import (\n    add,\n    take,\n)\n",
        "server/money.py": "from . import names\n",
        "server/names.py": "import money",
        "tools/log.py": "from os import path",
    }

    assert count_dependents(texts) == {
        "server/main.py": 0,
        "server/shop/__init__.py": 1,
        "server/shop/cart.py": 1,
        "server/money.py": 3,
        "server/names.py": 3,
        "tools/log.py": 1,
    }


def test_follows_the_imports_of_a_website() -> None:
    """Each builder writes them another way."""
    texts = {
        "src/App.tsx": 'import { List } from "./List"\nimport "@/lib/api"\n',
        "src/List.tsx": 'const x = require("../src/items")\nimport React from "react"',
        "src/items/index.ts": 'export * from "./one.js"',
        "src/items/one.ts": 'const later = import("@/lib/api.ts")',
        "src/lib/api.ts": "",
        "src/unused.js": 'import x from "./nowhere"',
        "index.html": 'import "./src/App"',
    }

    assert count_dependents(texts) == {
        "src/App.tsx": 0,
        "src/List.tsx": 1,
        "src/items/index.ts": 2,
        "src/items/one.ts": 3,
        "src/lib/api.ts": 4,
        "src/unused.js": 0,
    }
