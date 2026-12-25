"""A set of sizes gets a name in one app, and works in the next one."""

import base64
import json
import shutil
from pathlib import Path
from typing import Any

import presets
import pytest

from tests.github.conftest import fake_github, key
from tests.github.fake import Answer, FakeGitHub
from tests.scope.conftest import HERE, apply, change, data, page
from tests.status.apps import HOME, put_repo

__all__ = ["fake_github", "key"]

FILE = f"{HOME}/contents/presets.json"
WEEKEND = {"songs": "Skeletal", "sign-in": "Skeletal"}


def put_presets(fake: FakeGitHub, text: str) -> None:
    """Pretend that these presets were saved before."""
    held = base64.b64encode(text.encode()).decode()
    fake.on("GET", f"{FILE}?ref=HEAD", Answer(body={"content": held, "sha": "old"}))


def hold(**named: dict[str, str]) -> str:
    """Return the file with these presets in it."""
    return json.dumps({"presets": named})


@pytest.fixture(name="github")
def github_with_a_private_repo(fake: FakeGitHub, _key: None) -> FakeGitHub:
    """The person has a private repo, and one preset in it."""
    fake.on("GET", "/user", Answer(body={"login": "o"}))
    put_repo(fake, "o/app-goblin-apps")
    fake.on("PUT", FILE, Answer(200, {}))
    put_presets(fake, hold(weekend=WEEKEND))
    return fake


@pytest.fixture(name="scoped")
def make_scoped_app(app: Path, brief: str, capsys: pytest.CaptureFixture[str]) -> Path:
    """Make an app whose sizes were chosen."""
    assert apply(app, brief) == 0
    capsys.readouterr()
    return app


def run(fake: FakeGitHub, *given: object, code: int = 0) -> None:
    """Run the script the way a skill does."""
    assert presets.main([*map(str, given)], api=fake.url) == code


def sizes(app: Path) -> dict[str, tuple[str, bool]]:
    """Return each saved size, and whether someone chose it."""
    held = data(app, "scope.json")["features"]
    return {each["id"]: (each["size"], each["chosen"]) for each in held}


def written(fake: FakeGitHub) -> Any:
    """Return the presets that were saved."""
    (save,) = fake.changes()
    assert save[:2] == ("PUT", FILE)
    assert save[2]["sha"] == "old"
    return json.loads(base64.b64decode(save[2]["content"]))["presets"]


def test_a_preset_joins_the_ones_that_are_there(
    github: FakeGitHub, scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It holds the size of every feature, and nothing that anyone wrote."""
    run(github, "save", " first  show ", "--folder", scoped)

    chosen = {feature: size for feature, (size, _) in sizes(scoped).items()}
    assert written(github) == {"weekend": WEEKEND, "first show": chosen}
    said = capsys.readouterr().out
    assert said == 'Saved "first show", with a size for 4 features.\n'


def test_a_name_is_not_taken_over_without_a_yes(
    github: FakeGitHub, scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The old sizes would be gone."""
    run(github, "save", "Weekend", "--folder", scoped, code=1)

    assert 'called "weekend" already' in capsys.readouterr().err
    assert not github.changes()

    run(github, "save", "Weekend", "--replace", "--folder", scoped)

    assert [*written(github)] == ["Weekend"]


@pytest.mark.parametrize("name", ["", "  ", "x" * 61])
def test_a_name_has_to_be_one(
    github: FakeGitHub, scoped: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """They ask for it by this name later."""
    run(github, "save", name, "--folder", scoped, code=1)

    assert "a name of 60 characters at most" in capsys.readouterr().err
    assert not github.changes()


def test_a_name_can_be_as_long_as_that(github: FakeGitHub, scoped: Path) -> None:
    """The last length that fits."""
    run(github, "save", "x" * 60, "--folder", scoped)

    assert "x" * 60 in written(github)


def test_an_app_without_sizes_has_nothing_to_save(
    github: FakeGitHub, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody chose them yet."""
    run(github, "save", "weekend", "--folder", app, code=1)

    assert "Nobody chose the sizes yet." in capsys.readouterr().err


def test_a_preset_sets_the_features_it_names(
    github: FakeGitHub, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The others stand at the goblin's pick, and the person hears that."""
    capsys.readouterr()
    run(github, "load", "WEEKEND", "--folder", app)

    assert sizes(app) == {
        "songs": ("Skeletal", True),
        "sign-in": ("Skeletal", True),
        "practice": ("Skeletal", False),
        "print": ("Bloated", False),
    }
    said = capsys.readouterr().out
    assert said.startswith("Saved in SCOPE.md and SPEC.md.")
    assert "- Printing (print): Bloated" in said
    assert "this app doesn't" not in said
    assert "| The song list | Skeletal |" in page(app, "SCOPE.md")


def test_a_feature_this_app_lacks_is_skipped_and_named(
    github: FakeGitHub, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The rest of the preset still counts."""
    put_presets(github, hold(shop=WEEKEND | {"basket": "Lean", "stock": "Solid"}))
    capsys.readouterr()
    run(github, "load", "shop", "--folder", app)

    assert sizes(app)["songs"] == ("Skeletal", True)
    assert capsys.readouterr().out.endswith(
        "The preset has these too, and this app doesn't:\n- basket\n- stock\n"
    )


def test_a_preset_for_another_kind_of_app_changes_nothing(
    github: FakeGitHub, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Loading none of it isn't loading it."""
    put_presets(github, hold(shop={"basket": "Lean"}))
    run(github, "load", "shop", "--folder", app, code=1)

    assert 'none of the features in "shop"' in capsys.readouterr().err
    assert not (app / "docs/goblin/scope.json").exists()


def test_sizes_they_chose_here_stay_unless_the_preset_names_them(
    github: FakeGitHub, scoped: Path
) -> None:
    """A note beside one of them stays too."""
    assert change(scoped, "practice", "Lean") == 0
    notes = [each["note"] for each in data(scoped, "scope.json")["features"]]
    run(github, "load", "weekend", "--folder", scoped)

    assert sizes(scoped)["practice"] == ("Lean", True)
    assert sizes(scoped)["songs"] == ("Skeletal", True)
    after = [each["note"] for each in data(scoped, "scope.json")["features"]]
    assert after == notes


def test_an_app_that_is_there_starts_from_what_it_does_today(
    github: FakeGitHub, app: Path
) -> None:
    """Nothing gets cut because a preset doesn't name it."""
    shutil.copy(HERE / "half_built.json", app / "docs/goblin/spec.json")
    (app / "docs/goblin/SPEC.md").unlink()
    put_presets(github, hold(club={"waiting": "Lean"}))
    run(github, "load", "club", "--folder", app)

    assert sizes(app) == {
        "classes": ("Skeletal", False),
        "cancel": ("Solid", False),
        "waiting": ("Lean", True),
        "payments": ("Lean", False),
    }


def test_a_wrong_name_shows_the_right_ones(
    github: FakeGitHub, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They may remember it another way."""
    run(github, "load", "holiday", "--folder", app, code=1)
    assert 'called "holiday". There are: "weekend".' in capsys.readouterr().err

    del github.answers["GET", f"{FILE}?ref=HEAD"]
    run(github, "load", "holiday", "--folder", app, code=1)
    assert "There are: none yet." in capsys.readouterr().err


def test_the_list_shows_what_each_one_holds(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A name alone may not say enough."""
    run(github, "list")
    assert capsys.readouterr().out == "- weekend: songs Skeletal, sign-in Skeletal\n"

    put_presets(github, hold())
    run(github, "list")
    assert capsys.readouterr().out == "There are no presets yet.\n"


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        "{}",
        '{"presets": []}',
        '{"presets": {"weekend": ["songs"]}}',
        hold(weekend={"songs": "Huge"}),
        hold(weekend={"songs|": "Lean"}),
        '{"presets": {"weekend": {"songs": ["Lean"]}}}',
        pytest.param("[" * 200_000, id="nested"),
    ],
)
def test_damaged_presets_are_never_written_over(
    github: FakeGitHub, scoped: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """Starting again would lose every one of them."""
    put_presets(github, text)
    run(github, "save", "new", "--folder", scoped, code=1)

    assert "presets.json in o/app-goblin-apps is damaged" in capsys.readouterr().err
    assert not github.changes()


def test_a_public_repo_gets_no_preset(github: FakeGitHub, scoped: Path) -> None:
    """The names of features say what somebody is building."""
    put_repo(github, "o/app-goblin-apps", private=False)
    run(github, "save", "new", "--folder", scoped, code=1)
    run(github, "list", code=1)

    assert not github.changes()


def test_a_private_repo_out_of_reach_is_not_an_empty_one(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The presets may be there."""
    del github.answers["GET", HOME]
    run(github, "list", code=3)

    assert "Can't reach o/app-goblin-apps" in capsys.readouterr().err


def test_the_script_needs_a_key(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without one, GitHub shows nothing private."""
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    run(fake, "list", code=1)

    assert "No GitHub key" in capsys.readouterr().err
