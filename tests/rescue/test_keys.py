"""The key check finds each key that people could have seen, and shows none."""

import base64
import json
from pathlib import Path
from typing import Any

import pytest
from goblin.rescue.checks.keys import check_keys
from goblin.rescue.checks.result import Result
from goblin.rescue.checks.visitors import find_visitor_files
from goblin.rescue.files import read_app
from goblin.rescue.key_names import find_keys

from tests.rescue.sample import ANSWERS, commit, git

# They have the shape of real ones, and never opened anything. They're put
# together here, so that no scanner takes this file for a leak.
RANDOM = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8"  # pragma: allowlist secret
STRIPE = f"sk_live_{RANDOM}"
PUBLIC = f"pk_live_{RANDOM}"
GOOGLE = f"AIza{RANDOM[:35]}"
KIND = {
    "what the browser downloads": "key that visitors download",
    "the code": "key in the code",
    "the history": "key in the history",
}
NO_HISTORY = "There's no history here to show whether that file was ever shared."


def token(held: object) -> str:
    """Make a signed token that nobody signed."""
    parts = ({"alg": "HS256"}, held)
    made = [base64.urlsafe_b64encode(json.dumps(each).encode()) for each in parts]
    return ".".join([*(each.decode().rstrip("=") for each in made), RANDOM])


def check(folder: Path, files: dict[str, str]) -> Result:
    """Write an app's files, and look for keys in them."""
    write(folder, files)
    return check_keys(read_app(folder), folder)


def write(folder: Path, files: dict[str, str]) -> None:
    """Write some files of an app."""
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def start_repo(folder: Path, files: dict[str, str]) -> None:
    """Commit some files as an app's first version."""
    git(folder, "init", "--quiet", "--initial-branch=main")
    write(folder, files)
    commit(folder, "First version")


def test_every_planted_key_is_found(app: Path) -> None:
    """Each one is where the answer file says, and the public one is fine."""
    result = check_keys(read_app(app), app)

    found = {(leak.what.split()[0], leak.kind) for leak in result.leaks}
    assert found == {
        (each["name"], KIND[each["seen_in"]]) for each in ANSWERS["exposed_keys"]
    }
    assert len(result.leaks) == len(ANSWERS["exposed_keys"])
    for each in ANSWERS["exposed_keys"]:
        (leak,) = (one for one in result.leaks if one.what.startswith(each["name"]))
        assert leak.where.startswith(f"{each['file']}, ")
    assert result.fine == ["PAYMENTS_PUBLIC_KEY is made to be public."]
    assert not result.unsure


def test_no_value_is_ever_shown(app: Path) -> None:
    """The report could be shared."""
    values = {key.value for key in _keys(app)}

    shown = repr(check_keys(read_app(app), app))

    assert values
    assert not any(value in shown for value in values)


def _keys(app: Path) -> list[Any]:
    """Return the sample's keys that have a value."""
    held = read_app(app)
    return [key for key in find_keys(held) if key.value]


def test_it_says_who_can_see_each_key(tmp_path: Path) -> None:
    """Each place has words of its own."""
    start_repo(
        tmp_path,
        {
            "index.html": f'<script>const PAY_KEY = "{STRIPE}"</script>',
            "server.py": f'MAIL_KEY = "{RANDOM}"',
            "old.py": f'OLD_KEY = "{RANDOM[::-1]}"',
        },
    )
    (tmp_path / "old.py").unlink()
    commit(tmp_path, "Take it out")

    result = check(tmp_path, {})

    assert [leak.what for leak in result.leaks] == [
        "PAY_KEY (a Stripe key) is in what every visitor downloads.",
        "MAIL_KEY is in the code, for anyone who can open it.",
        "OLD_KEY isn't in the code any more, and an old commit holds it.",
    ]


def test_a_settings_file_that_no_commit_holds_is_fine(tmp_path: Path) -> None:
    """That's where a key belongs."""
    start_repo(tmp_path, {".gitignore": ".env"})

    result = check(tmp_path, {".env": f"PAY_KEY='{STRIPE}' # live"})

    assert not result.leaks
    assert result.fine == [
        "PAY_KEY (a Stripe key) is in a settings file that no commit holds."
    ]


def test_a_settings_file_with_no_history_is_a_question(tmp_path: Path) -> None:
    """A folder alone can't show who had the file."""
    result = check(tmp_path, {"api/.env.local": f"PAY_KEY={STRIPE}"})

    assert not result.leaks
    assert not result.fine
    (words,) = result.unsure
    assert words.endswith(NO_HISTORY)


def test_a_key_that_moved_to_a_settings_file_is_still_out(tmp_path: Path) -> None:
    """Moving it doesn't take it out of the old commit."""
    start_repo(tmp_path, {"pay.py": f'PAY_KEY = "{STRIPE}"'})
    write(tmp_path, {".gitignore": ".env", "pay.py": ""})
    commit(tmp_path, "Move the key")

    (leak,) = check(tmp_path, {".env": f"PAY_KEY={STRIPE}"}).leaks

    assert leak.kind == "key in the history"
    assert leak.where.startswith("pay.py, in commit ")


def test_an_older_key_with_the_same_name_is_found_too(tmp_path: Path) -> None:
    """The new one doesn't turn the old one off."""
    start_repo(tmp_path, {"pay.py": f'PAY_KEY = "{STRIPE}"'})
    write(tmp_path, {"pay.py": f'PAY_KEY = "{STRIPE[::-1]}"'})
    commit(tmp_path, "Change the key")

    result = check(tmp_path, {})

    assert [leak.kind for leak in result.leaks] == [
        "key in the code",
        "key in the history",
    ]


@pytest.mark.parametrize(
    "line",
    [
        f"PAYMENTS_KEY={PUBLIC}",
        f"MAPBOX_TOKEN=pk.eyJ{RANDOM}",
        f"VITE_POSTHOG_KEY=phc_{RANDOM}",
        f"SUPABASE_KEY=sb_publishable_{RANDOM}",
        f"SUPABASE_KEY={token({'role': 'anon'})}",
        f"SENTRY_DSN=https://{RANDOM[:32]}@o1.ingest.sentry.io/42",
        f"NEXT_PUBLIC_ANON_KEY={RANDOM}",
        f"stripe_publishable_key={RANDOM}",
    ],
)
def test_a_key_thats_made_to_be_public_isnt_a_leak(tmp_path: Path, line: str) -> None:
    """Calling these leaks would teach people to skip the list."""
    result = check(tmp_path, {".env": line})

    assert not result.leaks
    assert not result.unsure
    assert len(result.fine) == 1
    assert result.fine[0].endswith("is made to be public.")


@pytest.mark.parametrize(
    "line",
    [
        f"VITE_PUBLIC_KEY={STRIPE}",
        f"NEXT_PUBLIC_KEY={RANDOM}",
        f"VITE_SUPABASE_ANON_KEY={token({'role': 'service_role'})}",
        f"VITE_SUPABASE_ANON_KEY={token({'sub': 'anon'})}",
        f"VITE_SUPABASE_ANON_KEY=eyJ{RANDOM}.eyJ{RANDOM}.{RANDOM}",
        "REACT_APP_ADMIN_PASSWORD=kiln24",
    ],
)
def test_a_name_that_says_public_doesnt_make_it_so(tmp_path: Path, line: str) -> None:
    """What the key is counts for more than what someone called it."""
    result = check(tmp_path, {".env": line})

    assert [leak.kind for leak in result.leaks] == ["key that visitors download"]
    assert not result.fine
    assert not result.unsure


@pytest.mark.parametrize(
    "line",
    [
        "PAY_KEY=your-stripe-key-here",
        "PAY_KEY=",
        "KEY_SIZE=2048",
        "DATABASE_URL=postgres://localhost/kiln",
        "ADMIN_PASSWORD=five5",
        "ADMIN_PASSWORD=change-me-please",
    ],
)
def test_a_stand_in_isnt_a_key(tmp_path: Path, line: str) -> None:
    """An example file is full of these."""
    assert check(tmp_path, {".env": line}) == Result()


@pytest.mark.parametrize("line", ["ADMIN_PASSWORD=kiln24", "MAIL_KEY=abcdefghijkl"])
def test_a_plain_value_in_a_settings_file_counts(tmp_path: Path, line: str) -> None:
    """People make up passwords, and some keys hold only letters."""
    start_repo(tmp_path, {".env": line})

    assert [leak.kind for leak in check(tmp_path, {}).leaks] == ["key in the code"]


def test_a_google_key_in_the_site_is_a_question(tmp_path: Path) -> None:
    """It's meant to be there for maps, and can open more than maps."""
    result = check(tmp_path, {"index.html": f'<script>key = "{GOOGLE}"</script>'})

    assert not result.leaks
    assert "Google's console limits what it opens" in result.unsure[0]


def test_a_google_key_on_the_server_is_a_leak(tmp_path: Path) -> None:
    """Nothing there needs it to be public."""
    (leak,) = check(tmp_path, {"server.py": f'MAPS_KEY = "{GOOGLE}"'}).leaks

    assert leak.kind == "key in the code"


def test_a_secret_that_the_build_puts_in_the_site_is_a_leak(tmp_path: Path) -> None:
    """The value sits on the hosting page, and the name gives it away."""
    text = (
        "import.meta.env.VITE_MAIL_SECRET; import.meta.env.VITE_MAPS_KEY;"
        "import.meta.env.VITE_ANON_KEY; process.env.PAY_SECRET"
    )

    result = check(tmp_path, {"src/a.ts": text, "src/b.ts": text})

    (leak,) = result.leaks
    assert leak.what == (
        "VITE_MAIL_SECRET gets built into what every visitor downloads."
    )
    assert leak.where == "src/a.ts, line 1; src/b.ts, line 1"
    assert result.unsure == [
        "VITE_MAPS_KEY gets built into what every visitor downloads. "
        "Ask whether what it opens is private."
    ]


def test_a_name_whose_value_is_known_is_judged_once(tmp_path: Path) -> None:
    """The settings file and the code that asks for it are one key."""
    result = check(
        tmp_path,
        {
            ".env": f"VITE_PAY_SECRET={STRIPE}",
            "src/pay.ts": "import.meta.env.VITE_PAY_SECRET",
        },
    )

    assert len(result.leaks) == 1


@pytest.mark.parametrize("home", ["dist", "web/build", "web/.next/static"])
def test_a_built_site_is_read_too(tmp_path: Path, home: str) -> None:
    """The build can put a key there that no file of the code holds."""
    text = f'let a="{STRIPE}";let token="{RANDOM}"'

    result = check(tmp_path, {f"{home}/app.js": text})

    (leak,) = result.leaks
    assert leak.what == (
        "A Stripe key with no name is in what every visitor downloads."
    )
    assert leak.where == f"{home}/app.js, line 1"
    assert not result.unsure


def test_a_built_site_thats_too_big_is_said(tmp_path: Path) -> None:
    """A gap that nobody mentions looks like a clean result."""
    result = check(tmp_path, {"dist/app.js": "x" * 1_000_001})

    assert result.unsure == ["dist: some files are over 1 MB."]


def test_many_places_are_counted(tmp_path: Path) -> None:
    """Three are enough to look it up."""
    text = f'PAY_KEY = "{STRIPE}"'

    (leak,) = check(tmp_path, {f"{name}.py": text for name in "abcde"}).leaks

    assert leak.where == "a.py, line 1; b.py, line 1; c.py, line 1; and 2 more"


def test_the_files_that_visitors_get_are_followed() -> None:
    """The walk goes from page to script to what the script brings in."""
    texts = {
        "web/index.html": '<script type="module" src="/src/start.ts"></script>',
        "web/src/start.ts": 'import x from "./pages"; import y from "@/lib/money"',
        "web/src/pages/index.tsx": 'const z = await import("../../shared/names.js")',
        "web/src/lib/money.ts": 'require("./rates"); import "react"; import "./start"',
        "web/src/lib/rates.js": 'import "../start"',
        "web/shared/names.js": 'import "~/lib/none"',
        "api/server.ts": 'import "./secret"',
        "api/secret.ts": "",
        "widget.ts": '"use client";',
        "public/sw.js": "",
        "phone/App.js": 'import "./look"',
        "phone/look.ts": "",
        "api/index.js": "",
    }

    assert find_visitor_files(texts) == texts.keys() - {
        "api/server.ts",
        "api/secret.ts",
        "api/index.js",
    }


def test_a_short_import_without_a_src_folder_is_followed() -> None:
    """Some apps keep their code at the top."""
    texts = {"App.tsx": 'import "@/lib/pay"', "lib/pay.ts": ""}

    assert find_visitor_files(texts) == set(texts)


@pytest.mark.parametrize(
    "path",
    [
        *(f"src/pay.{end}" for end in ("ts", "tsx", "js", "jsx", "mjs", "vue")),
        *("src/pay.svelte", "src/pay/index.ts", "src/pay/index.tsx"),
        *("src/pay/index.js", "src/pay/index.jsx", "src/pay"),
    ],
)
def test_an_import_can_leave_out_the_end_of_a_name(path: str) -> None:
    """People write the short form almost always."""
    texts = {"help.htm": "", "src/main.tsx": "import { pay } from './pay'", path: ""}

    assert find_visitor_files(texts) == set(texts)
