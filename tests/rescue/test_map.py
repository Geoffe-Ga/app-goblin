"""The map finds every part of an app, shows no key and changes nothing."""

import os
from hashlib import sha256
from itertools import chain
from pathlib import Path

import pytest
import rescue_map
from goblin.rescue.files import BIGGEST, read_app, repo_name
from goblin.rescue.key_names import find_keys
from goblin.rescue.parts import Map, draw_map

from tests.rescue.sample import ANSWERS, build_app, commit, git

# Made up, and put together here so that no scanner takes it for a leak.
VALUE = sha256(b"made up").hexdigest()[:40]
HUNTER = "hunter" + "2"
LOGIN = f"ana:{VALUE}"
STRIPE = "sk_" + "live_" + VALUE

EMPTY = """Repos

No repo. This folder isn't tied to one.

## Live sites

No address of its own in the code.

## Databases

None in the code.

## Keys

No key in the code or its history.

## Packages

No list of packages.

## Outside services

None in the code.

## Not looked at

- The history. This folder came without one
"""


def map_of(folder: Path, **files: str) -> Map:
    """Map an app with these files. In a name, __ stands for a / and _ for a dot."""
    for key, text in files.items():
        path = folder / key.replace("__", "/").replace("_", ".")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return draw_map(read_app(folder))


def key_names(found: Map) -> list[str]:
    """Return the names of the keys on a map, in order."""
    return [key.name for key in found.keys]


def fingerprints(folder: Path) -> dict[str, str]:
    """Return what each file holds, git's own files included."""
    return {
        str(path): sha256(path.read_bytes()).hexdigest()
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_finds_every_part_in_the_answer_file(app: Path) -> None:
    """The sample app is made for this."""
    found = draw_map(read_app(app))

    assert {
        "repos": found.repos,
        "sites": sorted(found.sites),
        "databases": sorted(found.databases),
        "tables": sorted(found.tables),
        "keys": sorted(set(key_names(found))),
        "packages": sorted(chain.from_iterable(found.packages.values())),
        "services": sorted(found.services),
    } == ANSWERS["parts"]


def test_the_page_names_each_part_and_no_value(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A person can look each one up, and the page is fit to share."""
    assert rescue_map.main(["--app", str(app)]) == 0

    page = capsys.readouterr().out
    for names in ANSWERS["parts"].values():
        assert [name for name in names if name not in page] == []
    values = [key.value for key in find_keys(read_app(app)) if key.value]
    assert len(values) == len(ANSWERS["parts"]["keys"])
    assert [value for value in values if value in page] == []
    assert "- PAYMENTS_SECRET_KEY: src/config.ts, line 4\n" in page
    assert "- WRITING_HELPER_KEY: src/describe.ts, in commit " in page
    assert "Other addresses in the code" not in page
    assert "It doesn't say which keys or tables are exposed." in page


def test_changes_nothing_in_the_app(
    app: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Looking comes first, and only looking."""
    before = fingerprints(app)
    page = tmp_path / "rescue" / "MAP.md"

    assert rescue_map.main(["--app", str(app), "--save", str(page)]) == 0

    assert fingerprints(app) == before
    assert page.read_text(encoding="utf-8") == capsys.readouterr().out


def test_wont_keep_the_page_inside_the_app(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Even a new file is a change."""
    inside = app / "docs" / "MAP.md"

    assert rescue_map.main(["--app", str(app), "--save", str(inside)]) == 1

    assert "outside the app's folder" in capsys.readouterr().err
    assert not inside.parent.exists()


def test_a_folder_that_isnt_there_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty map would say that there's nothing to rescue."""
    missing = tmp_path / "missing"

    assert rescue_map.main(["--app", str(missing)]) == 1

    assert f"{missing}: No such file" in capsys.readouterr().err


def test_an_empty_folder_gets_a_whole_page(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each part says that nothing was found, so no gap looks like a mistake."""
    assert rescue_map.main(["--app", str(tmp_path)]) == 0

    assert capsys.readouterr().out.partition("\n## ")[2] == EMPTY


# What isn't looked at


def test_says_what_it_didnt_look_at(tmp_path: Path) -> None:
    """A person can't lean on a map that hides its gaps."""
    (tmp_path / "app.db").write_bytes(b"\0data")
    (tmp_path / "cat.png").write_bytes(b"\0cat")
    (tmp_path / "link.js").symlink_to(tmp_path / "missing.js")
    (tmp_path / "shared").symlink_to(tmp_path / "web")
    os.mkfifo(tmp_path / "pipe")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "x.js").write_text(STRIPE, encoding="utf-8")
    found = map_of(
        tmp_path,
        big_js="x" * (BIGGEST + 1),
        go_mod="module kiln",
        node_modules="",
        web__dist__main_js=f'const KEY = "{STRIPE}"',
        fine_js="x" * BIGGEST,
    )

    assert sorted(found.unread) == [
        "The history. This folder came without one",
        "The packages that go.mod lists",
        "app.db and 1 more like it, with no text to read",
        "big.js, which is over 1 MB",
        "link.js, which is a link to somewhere else",
        "pipe, which isn't an ordinary file",
        "shared, which is a link to somewhere else",
        "web/dist, which holds other people's code or a build",
    ]
    assert not found.keys


def test_a_file_or_folder_it_may_not_read_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One locked file doesn't stop the rest of the map."""
    (tmp_path / "locked.js").write_text("x", encoding="utf-8")
    real = Path.read_bytes

    def refuse(path: Path) -> bytes:
        if path.name == "locked.js":
            raise PermissionError(13, "Permission denied", str(path))
        return real(path)

    monkeypatch.setattr(Path, "read_bytes", refuse)

    found = map_of(tmp_path, a_js=f'const KEY = "{STRIPE}"')

    assert "locked.js, which can't be read" in found.unread
    assert key_names(found) == ["KEY"]


def test_a_folder_it_may_not_list_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Walking past it in silence would leave a hole in the map."""
    (tmp_path / "private").mkdir()
    real = os.scandir

    def refuse(path: Path) -> object:
        if Path(path).name == "private":
            raise PermissionError(13, "Permission denied", str(path))
        return real(path)

    monkeypatch.setattr(os, "scandir", refuse)

    assert "private, which can't be read" in map_of(tmp_path).unread


def test_a_copy_without_its_older_history_says_so(app: Path, tmp_path: Path) -> None:
    """A key could still be in the part that's missing."""
    git(tmp_path, "clone", "--quiet", "--depth=1", app.as_uri(), "short")

    found = draw_map(read_app(tmp_path / "short"))

    assert "WRITING_HELPER_KEY" not in key_names(found)
    assert "The older history. This copy holds only the newest part" in found.unread


def test_a_broken_repo_still_gets_a_map(tmp_path: Path) -> None:
    """The files can be read even when git can't answer."""
    (tmp_path / ".git").write_text("gitdir: nowhere", encoding="utf-8")

    found = map_of(tmp_path, a_js=f'const KEY = "{STRIPE}"')

    assert "The history. Git couldn't read it" in found.unread
    assert key_names(found) == ["KEY"]


# Repos


@pytest.mark.parametrize(
    ("address", "name"),
    [
        ("https://github.com/kiln/club.git", "github.com/kiln/club"),
        (f"https://{LOGIN}@github.com/kiln/club", "github.com/kiln/club"),
        ("git@github.com:kiln/club.git", "github.com/kiln/club"),
        ("ssh://git@git.kiln.example:2222/club.git", "git.kiln.example:2222/club"),
        ("ssh://git@github.com/kiln/club.git/", "github.com/kiln/club"),
        ("https://[broken/club", ""),
        ("/home/ana/club", ""),
        ("../club", ""),
    ],
)
def test_a_repo_is_named_without_its_password(address: str, name: str) -> None:
    """People paste a token into the address, and it stays there."""
    assert repo_name(address) == name


def test_names_every_remote_and_submodule(tmp_path: Path) -> None:
    """Part of the app can live in someone else's repo."""
    build_app(tmp_path)
    git(tmp_path, "remote", "add", "old", "git@gitlab.com:helper/kiln.git")
    text = '[submodule "ui"]\n\tpath = ui\n\turl = https://github.com/helper/ui\n'
    (tmp_path / ".gitmodules").write_text(text, encoding="utf-8")

    assert read_app(tmp_path).repos == [
        "github.com/helper/ui",
        *ANSWERS["parts"]["repos"],
        "gitlab.com/helper/kiln",
    ]


# Keys


@pytest.mark.parametrize(
    ("line", "names"),
    [
        ("const key = process.env.STRIPE_KEY;", ["STRIPE_KEY"]),
        ('process.env["API_TOKEN"]', ["API_TOKEN"]),
        ("import.meta.env.VITE_MAPS_KEY", ["VITE_MAPS_KEY"]),
        ('os.environ["MAIL_PASSWORD"]', ["MAIL_PASSWORD"]),
        ('os.environ.get("DATABASE_URL")', ["DATABASE_URL"]),
        ('os.getenv("SENTRY_DSN")', ["SENTRY_DSN"]),
        ('Deno.env.get("SERVICE_SECRET")', ["SERVICE_SECRET"]),
        ('url = env("REDIS_URL")', ["REDIS_URL"]),
        ("token: ${{ secrets.DEPLOY_TOKEN }}", ["DEPLOY_TOKEN"]),
        (f'{{ apiKey: "{VALUE}" }}', ["apiKey"]),
        (f'const API_KEY: string = "{VALUE}";', ["API_KEY"]),
        (f'"stripeSecretKey": "{VALUE}"', ["stripeSecretKey"]),
        (f'password = "{HUNTER}"', ["password"]),
        (f'const billing = "{STRIPE}";', ["billing"]),
        (f'connect("{STRIPE}")', ["A Stripe key with no name"]),
        ("process.env.PORT", []),
        ("<li key={each.id}>", []),
        ('<input type="password" name="password">', []),
        ('storageKey: "kiln-club-settings"', []),
        ('monkey = "a-long-value-1234567"', []),
        (f'password: "{HUNTER[:-1]}"', []),
    ],
)
def test_a_line_of_code_gives_up_its_key_names(
    tmp_path: Path, line: str, names: list[str]
) -> None:
    """Each way that code holds a key or asks for one."""
    assert key_names(map_of(tmp_path, app_ts=line)) == names


def test_a_settings_file_gives_up_its_key_names(tmp_path: Path) -> None:
    """An example file has no values, and still says what the app needs."""
    lines = f"PORT=3000\nexport MAIL_KEY=\n# a note\nBILLING={STRIPE}\nDB_URL=x\n"

    found = map_of(tmp_path, _env_example=lines)

    assert key_names(found) == ["MAIL_KEY", "BILLING", "DB_URL"]


def test_a_key_thats_still_there_isnt_listed_from_the_history(tmp_path: Path) -> None:
    """Every commit that ever touched it would fill the page."""
    build_app(tmp_path)
    before = find_keys(read_app(tmp_path))
    config = tmp_path / "src" / "config.ts"
    config.write_text(f"\n{config.read_text(encoding='utf-8')}", encoding="utf-8")
    commit(tmp_path, "Move it down")

    after = find_keys(read_app(tmp_path))

    assert [key.name for key in after] == [key.name for key in before]


def test_the_history_gives_up_only_keys_that_could_still_work(tmp_path: Path) -> None:
    """An old name without a value is no use to anyone, and libraries are noise."""
    build_app(tmp_path)
    (tmp_path / "old.js").write_text("process.env.OLD_KEY", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    library = tmp_path / "node_modules" / "x.js"
    library.write_text(f'const THEIR_KEY = "{STRIPE}"', encoding="utf-8")
    commit(tmp_path, "Add some")
    git(tmp_path, "rm", "--quiet", "old.js", "node_modules/x.js")
    commit(tmp_path, "Remove them")

    names = {key.name for key in find_keys(read_app(tmp_path))}

    assert names == {*ANSWERS["parts"]["keys"]}


def test_a_key_shows_no_value_when_its_printed(tmp_path: Path) -> None:
    """A slip in later code mustn't put it in a log."""
    found = map_of(tmp_path, a_js=f'const KEY = "{STRIPE}"')

    assert found.keys[0].value == STRIPE
    assert STRIPE not in repr(found)


# Sites, databases and services


def test_tells_the_apps_own_sites_from_the_rest(tmp_path: Path) -> None:
    """Only the person knows whose the others are."""
    found = map_of(
        tmp_path,
        CNAME="www.kiln.example\n",
        app_js="""
          fetch("https://api.kiln.example/classes")
          open("https://kiln-club.lovable.app")
          see("https://react.dev/learn https://js.stripe.com/v3")
          send("https://hooks.helper.example/x")
          near("https://notkiln.example")
          fetch("http://localhost:3000")
        """,
    )

    assert sorted(found.sites) == [
        "https://api.kiln.example",
        "https://kiln-club.lovable.app",
        "https://www.kiln.example",
    ]
    assert list(found.services) == ["Stripe"]
    assert sorted(found.addresses) == ["hooks.helper.example", "notkiln.example"]


def test_a_home_on_a_shared_host_doesnt_claim_its_neighbors(tmp_path: Path) -> None:
    """Everyone's app there ends the same way."""
    found = map_of(
        tmp_path,
        package_json='{"homepage": "https://kiln.example"}',
        web__package_json='{"homepage": "https://github.com/kiln/club"}',
        old__package_json='{"homepage": 7}',
        odd__package_json='{"homepage": "https://[broken"}',
        bad__package_json="{",
        list__package_json="[]",
        app_js='"https://kiln.example.net" "https://github.com/kiln/club"',
    )

    assert list(found.sites) == ["https://kiln.example"]


def test_the_page_asks_whose_the_other_addresses_are(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person may not know that a helper's server is part of the app."""
    lines = 'send("https://hooks.helper.example/x")\n' * 5
    (tmp_path / "app.js").write_text(lines, encoding="utf-8")

    rescue_map.main(["--app", str(tmp_path)])

    page = capsys.readouterr().out
    assert "Ask whose these are.\n\n- hooks.helper.example: app.js, line 1; " in page
    assert "app.js, line 3; and 2 more\n" in page


def test_three_places_are_all_shown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing is left to count."""
    (tmp_path / "app.js").write_text("process.env.API_KEY\n" * 3, encoding="utf-8")

    rescue_map.main(["--app", str(tmp_path)])

    places = "app.js, line 1; app.js, line 2; app.js, line 3"
    assert f"- API_KEY: {places}\n" in capsys.readouterr().out


def test_finds_each_kind_of_database(tmp_path: Path) -> None:
    """Each one has data to back up."""
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "kiln.sqlite3").write_bytes(b"\0")
    found = map_of(
        tmp_path,
        a_js=f"""
          "postgresql://{LOGIN}@pg.kiln.example/kiln"
          "mysql://my.kiln.example" "mongodb+srv://u:p@mongo.kiln.example/x"
          "rediss://cache.kiln.example:6379" "postgres://u:p@localhost/kiln"
          "https://abcd1234.supabase.co"
        """,
    )

    assert list(found.databases) == [
        "postgres at pg.kiln.example",
        "mysql at my.kiln.example",
        "mongodb at mongo.kiln.example",
        "redis at cache.kiln.example",
        "abcd1234.supabase.co",
        "the file data/kiln.sqlite3",
    ]
    assert list(found.services) == ["Supabase"]


@pytest.mark.parametrize(
    ("rest", "found"),
    [
        ("ana:a/b@pg.kiln.example/kiln", ["postgres at pg.kiln.example"]),
        ("ana:a@b@pg.kiln.example:5432/kiln", ["postgres at pg.kiln.example"]),
        ("ana@pg.kiln.example?ssl=1", ["postgres at pg.kiln.example"]),
        ("pg.kiln.example", ["postgres at pg.kiln.example"]),
        ("pg.kiln.example:5432/kiln?ssl=1", ["postgres at pg.kiln.example"]),
        ("pg.kiln.example/kiln?to=a@b.example", []),
        ("ana:1/b@pg.kiln.example/kiln", ["postgres at pg.kiln.example"]),
        ("ana:a?b@pg.kiln.example", []),
        ("ana:1?b@pg.kiln.example", []),
        ("ana:1/2?b@pg.kiln.example", []),
        ("ana?b@pg.kiln.example", []),
        ("ana:a b@pg.kiln.example", []),
        ("${USER}:${PASS}@${HOST}/kiln", []),
    ],
)
def test_a_user_name_is_never_taken_for_the_host(
    tmp_path: Path, rest: str, found: list[str]
) -> None:
    """A password can hold any sign, and the name in front of it is private."""
    address = f'db = "postgres://{rest}"'

    assert list(map_of(tmp_path, a_js=address).databases) == found


def test_finds_tables_however_the_code_sets_them_up(tmp_path: Path) -> None:
    """The next checks try each table on this list."""
    found = map_of(
        tmp_path,
        a_sql="""
          CREATE TABLE IF NOT EXISTS public."members" (id int);
          create table `classes` (id int);
          -- create table old_notes
        """,
        schema_prisma="model Booking {\n  id Int @id\n}\n",
        b_ts='export const messages = pgTable("messages", {})',
        c_py='    __tablename__ = "payments"',
        d_rb='  create_table "teachers", force: :cascade do |t|',
    )

    assert sorted(found.tables) == [
        *("Booking", "classes", "members", "messages", "payments", "teachers")
    ]


def test_reads_each_list_of_packages(tmp_path: Path) -> None:
    """A damaged list is skipped, and a name that can't be one is left out."""
    found = map_of(
        tmp_path,
        web__package_json='{"dependencies": {"react": "1", "Not A Name": "1"},'
        ' "devDependencies": {"vite": "1"}, "optionalDependencies": []}',
        requirements_dev_txt="# x\n-r base.txt\nruff>=1 # lint\n\nhttpx[http2]==1\n",
        pyproject_toml='[project]\ndependencies = ["flask>=3"]\n'
        '[tool.poetry.dependencies]\npython = "^3.11"\nrich = "1"\n',
        api__pyproject_toml='project = 1\ntool = 1\npackages = "x"\n',
        api__Pipfile='[packages]\nboto3 = "*"\n',
        bad__pyproject_toml="[",
    )

    assert {key: sorted(names) for key, names in found.packages.items()} == {
        "npm": ["react", "vite"],
        "pypi": ["boto3", "flask", "httpx", "rich", "ruff"],
    }
    assert list(found.services) == ["Amazon Web Services"]


def test_a_service_needs_its_whole_name(tmp_path: Path) -> None:
    """STRIPE_KEY is Stripe, stripeKey too, and LAWS_TOKEN isn't Amazon's."""
    found = map_of(
        tmp_path,
        a_js="process.env.LAWS_TOKEN + process.env.twilioToken",
        b_js=f'const billing = "{STRIPE}"',
    )

    assert list(found.services) == ["Stripe", "Twilio"]


def test_nothing_in_a_name_can_hide_or_leak(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The names of files come from outside, and they end up on the page."""
    for name in ("a\u200bb.js", f"{STRIPE}.js", "long" * 40 + ".js"):
        (tmp_path / name).write_text("process.env.API_KEY", encoding="utf-8")

    rescue_map.main(["--app", str(tmp_path)])

    page = capsys.readouterr().out
    assert "a<U+200B>b.js, line 1" in page
    assert "(hidden).js, line 1" in page
    assert STRIPE not in page
    assert f"{'long' * 30}..., line 1" in page
