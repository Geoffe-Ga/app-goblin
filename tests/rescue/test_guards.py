"""A broken function shows which visits go through it."""

import sys
from pathlib import Path

import pytest
from goblin.rescue.refactor.guards import Spot, can_break, find_guards
from goblin.rescue.refactor.measure import measure
from goblin.rescue.repair.behavior import BehaviorError
from goblin.rescue.repair.replay import CopyError

from tests.rescue.watched import NOTHING, ONE, PAGE, write_app


def spots_in(app: Path, name: str, *functions: str) -> list[Spot]:
    """Find functions by their names."""
    text = (app / name).read_text(encoding="utf-8")
    found = {each.name: each for each in measure({name: text}).files[name]}
    return [Spot(name, found[each]) for each in functions]


def test_names_the_visits_that_go_through_a_function(tmp_path: Path) -> None:
    """The others would let a mistake through."""
    app = write_app(tmp_path, [ONE, PAGE])
    text = (app / "app.py").read_text(encoding="utf-8")
    split = '    if self.path == "/page":\n            return page(self)\n        body'
    extra = (
        "def page(handler):\n    handler.send_response(200)\n"
        "    handler.send_header('Content-Length', '2')\n    handler.end_headers()\n"
        "    handler.wfile.write(b'hi')\n\n\ndef old():\n    pass\n\n\nclass Handler"
    )
    text = text.replace("    body", split, 1).replace("class Handler", extra, 1)
    (app / "app.py").write_text(text, encoding="utf-8")

    both, page, unused = spots_in(app, "app.py", "answer", "page", "old")

    assert find_guards(app, [both, page, unused]) == {
        both: ["a stranger: GET /one", "a stranger: GET /page"],
        page: ["a stranger: GET /page"],
        unused: [],
    }


def test_the_apps_own_files_stay_as_they_are(tmp_path: Path) -> None:
    """Only the copy gets broken, and it's gone afterwards."""
    app = write_app(tmp_path, [ONE])
    before = (app / "app.py").read_bytes()

    find_guards(app, spots_in(app, "app.py", "answer"))

    assert (app / "app.py").read_bytes() == before


def test_a_copy_that_goes_down_says_nothing_about_later_visits(tmp_path: Path) -> None:
    """They fail too, whatever they go through."""
    app = write_app(tmp_path, [ONE, PAGE])
    path = app / "app.py"
    text = path.read_text(encoding="utf-8")
    fatal = "try:\n            list_answers(1)\n        except RuntimeError:\n"
    fatal += "            os._exit(1)\n        except TypeError:\n            pass\n"
    path.write_text(
        text.replace("        body", f"        {fatal}        body", 1),
        encoding="utf-8",
    )
    (spot,) = spots_in(app, "app.py", "list_answers")

    assert find_guards(app, [spot]) == {spot: ["a stranger: GET /one"]}


def test_a_function_that_the_app_starts_with_has_no_visit_to_name(
    tmp_path: Path,
) -> None:
    """Nothing answers, so nobody can tell the visits apart."""
    app = write_app(tmp_path, [ONE])
    path = app / "app.py"
    text = path.read_text(encoding="utf-8")
    path.write_text(f"def begin():\n    pass\n\n\nbegin()\n{text}", encoding="utf-8")
    (spot,) = spots_in(app, "app.py", "begin")

    assert find_guards(app, [spot]) == {spot: []}


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("main.go", "func go() {\n}\n"),
        ("tool.py", "def go(): return 1\n"),
        ("tool.py", "def go():\n    @print\n    def one(): pass\n"),
    ],
)
def test_a_function_that_cant_be_broken_has_no_guard(
    tmp_path: Path, name: str, text: str
) -> None:
    """Without a try, nobody knows that a visit would notice."""
    app = write_app(tmp_path, [ONE], **{name.replace(".", "_"): text})
    (spot,) = spots_in(app, name, "go")

    assert not can_break(spot, text)
    assert find_guards(app, [spot]) == {spot: []}


def test_breaks_code_with_braces_right_after_the_first_one(tmp_path: Path) -> None:
    """The copy here is a program that looks for the break in the file."""
    server = (
        "import sys\nfrom http.server import *\nfrom pathlib import Path\n"
        "class Handler(SimpleHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        broken = 'go(a) { throw new Error(' in Path('a.js').read_text()\n"
        "        self.send_response(500 if broken else 404)\n"
        "        self.send_header('Content-Length', '0')\n"
        "        self.end_headers()\n"
        "HTTPServer(('', int(sys.argv[1])), Handler).serve_forever()\n"
    )
    files = {"server_py": server, "a_js": "function go(a) {\n  return a\n}\n"}
    run = [sys.executable, "server.py", "{port}"]
    app = write_app(tmp_path, [NOTHING], run, **files)
    (spot,) = spots_in(app, "a.js", "go")

    assert find_guards(app, [spot]) == {spot: ["a stranger: GET /nowhere"]}


def test_an_app_that_changed_since_has_to_be_settled_first(tmp_path: Path) -> None:
    """Every visit that's off already would seem to notice."""
    app = write_app(tmp_path, [ONE | {"gets": {"status": 200, "data": 2}}])

    with pytest.raises(BehaviorError, match="Settle this first:\n- a stranger: GET"):
        find_guards(app, spots_in(app, "app.py", "answer"))


def test_an_app_without_visits_or_that_doesnt_start_is_refused(tmp_path: Path) -> None:
    """No clean-up begins without something that watches it."""
    with pytest.raises(BehaviorError, match="Nothing was written down yet"):
        find_guards(tmp_path, [])

    app = write_app(tmp_path, [ONE], [sys.executable, "-c", "pass"])
    with pytest.raises(CopyError, match="stopped before it answered"):
        find_guards(app, [])
