"""No sample reaches the person if they couldn't read it or press it."""

import json
from pathlib import Path
from typing import Any

import design
import pytest
from goblin.design.checks import contrast, find_problems
from goblin.design.page import PageError, read_page

BASE = {
    "ink": "#222222",
    "paper": "#ffffff",
    "line": "#767676",
    "act": "#0b57d0",
    "on": "#ffffff",
}
DATA: dict[str, Any] = {
    "looks": [
        {"when": {}, "colors": BASE, "sizes": {"button": 44}},
        {"when": {"accent": "green"}, "colors": {"act": "#146c2e"}},
        {
            "when": {"theme": "dark"},
            "colors": {"ink": "#eeeeee", "paper": "#111111", "act": "#a8c7fa"}
            | {"on": "#062e6f"},
        },
        {"when": {"theme": "dark", "accent": "green"}, "colors": {"act": "#6dd58c"}},
    ],
    "text": [["ink", "paper"], ["on", "act"]],
    "shapes": [["line", "paper"]],
    "controls": {"btn": "button"},
}
STYLES = """
/* A comment may say #fff or white. */
.w { background: var(--paper); color: var(--ink); --font: "Segoe UI", serif }
.w .btn, .w .link { background: var(--act); color: var(--on) }
.w .btn { min-height: var(--button) }
.w .btn { border: 2px solid var(--line); box-shadow: 0 1px 2px rgb(0 0 0 / .2) }
.w .btn .icon { height: 16px; width: 16px }
.w .btn::after { content: ""; height: 3px; background: var(--line) }
@media (min-width: 600px) { .w[data-shape=pill] .btn { border-radius: 99px } }
"""
SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "decide-design"


def make_page(data: object = None, styles: str = STYLES, body: str = "") -> str:
    """Write a design page around some data and styles."""
    looks = json.dumps(DATA if data is None else data)
    return (
        "<style>body { color: red }</style>"
        f'<style id="samples">{styles}</style>{body}'
        f'<script type="application/json" id="looks">{looks}</script>'
        "<script>const spec = 'Use #ff0000';</script>"
    )


def with_look(when: dict[str, str], **values: object) -> dict[str, Any]:
    """Return the data with one more look at the end."""
    return DATA | {"looks": [*DATA["looks"], {"when": when} | values]}


def problems(**changed: Any) -> list[str]:
    """Return what's wrong with a page."""
    return find_problems(read_page(make_page(**changed)))


@pytest.mark.parametrize(
    ("front", "back", "expected"),
    [
        ("#000000", "#ffffff", 21.0),
        ("#ffffff", "#FFFF00", 1.0738),
        ("#777777", "#ffffff", 4.4781),
        ("#0000ff", "#ff0000", 2.1489),
        ("#0a0a0a", "#0b0b0b", 1.0059),
        ("#123456", "#123456", 1.0),
    ],
)
def test_contrast_is_what_wcag_says(front: str, back: str, expected: float) -> None:
    """Known values, and the same whichever color is in front."""
    assert contrast(front, back) == pytest.approx(expected, abs=0.0001)
    assert contrast(front, back) == contrast(*(back, front))


def test_a_page_whose_samples_all_pass_can_be_shown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It still says what nobody checked."""
    page = tmp_path / "page.html"
    page.write_text(make_page(), encoding="utf-8")

    assert design.main(["check", str(page)]) == 0

    said = capsys.readouterr().out
    assert said.startswith("Every color pair and every control in the page's data")
    assert "Not checked: words over a picture" in said


def test_white_on_yellow_is_never_shown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It names the option, so that one can be fixed or left out."""
    page = tmp_path / "page.html"
    data = with_look({"accent": "yellow"}, colors={"act": "#ffff00"})
    page.write_text(make_page(data), encoding="utf-8")

    assert design.main(["check", str(page)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "on on act is 1.07 to 1 with accent=yellow. For text, it needs 4.5.\n"
        "Fix each of these in the page, or leave that option out. "
        "Then check it again.\n"
    )


def test_a_mix_that_only_fails_together_is_found() -> None:
    """Each option passes alone, and the person can pick both."""
    data = with_look({"theme": "dark", "accent": "green"}, colors={"act": "#0a3818"})

    assert problems(data=data) == [
        "on on act is 1.02 to 1 with accent=green, theme=dark. For text, it needs 4.5."
    ]


@pytest.mark.parametrize(
    ("kind", "color", "passes"),
    [
        ("text", "#767676", True),
        ("text", "#777777", False),
        ("shapes", "#949494", True),
        ("shapes", "#959595", False),
    ],
)
def test_words_need_more_than_shapes(kind: str, color: str, passes: bool) -> None:
    """These are the last grays that pass on white, and the first that don't."""
    looks = [{"colors": BASE | {"line": color}, "sizes": {"button": 44}}]
    data = DATA | {"looks": looks, "shapes": [], kind: [["line", "paper"]]}
    styles = ".btn { min-height: var(--button) }"

    if kind == "shapes":
        data |= {"text": [["ink", "paper"]]}

    assert (problems(data=data, styles=styles) == []) == passes


@pytest.mark.parametrize(("height", "passes"), [(44, True), (43.5, False), (20, False)])
def test_a_small_button_is_never_shown(height: float, passes: bool) -> None:
    """A 20-pixel button is too small for a finger."""
    data = with_look({"shape": "slim"}, sizes={"button": height})

    said = f"button is {height:g} pixels high with shape=slim. A finger needs 44."
    assert problems(data=data) == ([] if passes else [said])


@pytest.mark.parametrize(
    ("data", "said"),
    [
        (DATA | {"text": [["ink", "gone"]]}, "ink on gone: one has no color"),
        (DATA | {"controls": {"btn": "gone"}}, "gone: it has no size."),
        (DATA | {"controls": {"tab": "button"}}, ".tab has no min-height of"),
        (
            DATA | {"looks": [*DATA["looks"], {"when": {"a": "b"}, "colors": {}}]},
            "",
        ),
    ],
)
def test_a_name_that_leads_nowhere_is_found(data: object, said: str) -> None:
    """The sample would fall back to a color that nobody chose."""
    found = problems(data=data)

    assert bool(found) == bool(said)
    assert any(said in problem for problem in found) == bool(said)


@pytest.mark.parametrize(
    ("rule", "said"),
    [
        (".w .x { color: #FFF }", ".w .x has a color of its own, #FFF."),
        (".x { background: Yellow }", ".x has a color of its own, Yellow."),
        (
            ".x { border: 1px solid rgba(0,0,0,.1) }",
            ".x has a color of its own, rgba(.",
        ),
        (".x { fill: var(--gone, #000) }", ".x has a color of its own, #000."),
        (".x { --mine: tomato }", ".x has a color of its own, tomato."),
        (".w[data-a=b] { --act: var(--ink) }", ".w[data-a=b] sets --act again."),
        (".x { color: var(--ink); background: var(--act) }", ".x puts ink on act."),
        (".x { color: var(--line) }", ".x writes in line."),
        (".x { background-color: var(--line) }", ".x is filled with line."),
        (".w .btn.sm { min-height: 20px }", ".w .btn.sm sets min-height to 20px."),
        (".a, .btn:hover { HEIGHT: 2em }", ".a, .btn:hover sets height to 2em."),
        (".btn { max-width: 43px }", ".btn sets max-width to 43px."),
        (".btn, .x { height: 9px }", ".btn, .x sets height to 9px."),
    ],
)
def test_nothing_is_shown_that_was_not_measured(rule: str, said: str) -> None:
    """A value written into the styles would pass by without a check."""
    (problem,) = problems(styles=STYLES + rule)

    assert problem.startswith(said)


@pytest.mark.parametrize(
    "rule",
    [
        ".x { color: inherit; background: none; border-color: transparent }",
        ".btn { width: 44px }",
        ".btn { width: 100% }",
        ".btn + .x { height: 20px }",
        ".x { background: var(--paper) }",
        ".x { filter: url(#fff); color: var(--ink) }",
    ],
)
def test_harmless_styles_pass(rule: str) -> None:
    """A check that cries wolf gets skipped."""
    assert not problems(styles=STYLES + rule)


def test_a_color_inside_the_markup_is_found() -> None:
    """Pictures and samples often come from strings in the page's script."""
    body = (
        "\n<script>const a = `<path fill=\"#0f0\" style='color:var(--ink)'/>`</script>"
    )

    assert problems(body=body) == ['"#0f0" on line 11 has a color of its own, #0f0.']


@pytest.mark.parametrize(
    ("page", "said"),
    [
        ("<p>Hello</p>", 'The page has no "looks" block, so nothing was checked.'),
        (make_page(styles=" "), 'The page has no "samples" block'),
        (make_page([]), 'The "looks" block is damaged'),
        (make_page(DATA | {"looks": [7]}), 'The "looks" block is damaged'),
        (make_page(DATA | {"text": ["ink"]}), 'The "looks" block is damaged'),
        (make_page(DATA | {"text": []}), "names no text pairs or no controls."),
        (make_page(DATA | {"controls": {}}), "names no text pairs or no controls."),
        (make_page(with_look({}, colors={"ink": "#222"})), "'#222' isn't a color like"),
        (make_page().replace('{"looks"', "{looks"), 'The "looks" block is damaged'),
    ],
)
def test_a_page_that_cannot_be_checked_is_not_ready(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], page: str, said: str
) -> None:
    """No answer is never a pass."""
    (tmp_path / "page.html").write_text(page, encoding="utf-8")

    assert design.main(["check", str(tmp_path / "page.html")]) == 1
    assert said in capsys.readouterr().err


@pytest.mark.parametrize(
    "changed",
    [
        {"text": [["ink", ["paper"]]]},
        {"shapes": [[1, "paper"]]},
        {"controls": {"btn": ["button"]}},
        {"controls": ["btn"]},
        {"looks": [{"when": {"theme": ["dark"]}}]},
        {"looks": [{"sizes": {"button": float("nan")}}]},
        {"looks": [{"sizes": {"button": 1e999}}]},
    ],
)
def test_data_of_the_wrong_kind_is_damaged(changed: dict[str, object]) -> None:
    """A size that isn't a number would be neither too small nor big enough."""
    with pytest.raises(PageError, match='The "looks" block is damaged'):
        read_page(make_page(DATA | changed))


def test_data_nested_without_end_is_damaged() -> None:
    """It would run out of room to read it."""
    page = make_page().replace('{"looks"', "[" * 100_000 + '{"looks"')

    with pytest.raises(PageError, match='The "looks" block is damaged'):
        read_page(page)


@pytest.mark.parametrize(("questions", "is_checked"), [(13, True), (14, False)])
def test_too_many_mixes_are_refused_and_not_sampled(
    questions: int, is_checked: bool
) -> None:
    """Fourteen questions with one more option each make 16,384 mixes."""
    more = [{"when": {f"q{at}": "on"}, "colors": BASE} for at in range(questions)]
    page = read_page(make_page(DATA | {"looks": [DATA["looks"][0], *more]}))

    if is_checked:
        assert not find_problems(page)
    else:
        with pytest.raises(PageError, match=r"q0, q1, .* in 16,384 mixes"):
            find_problems(page)


def test_a_file_that_is_not_text_is_not_ready(tmp_path: Path) -> None:
    """A picture of a design isn't a page."""
    (tmp_path / "page.html").write_bytes(b"\xff\xfe\x00")

    assert design.main(["check", str(tmp_path / "page.html")]) == 1


def test_the_page_that_the_skill_copies_from_passes() -> None:
    """Every new design page starts from this one."""
    example = SKILL / "assets" / "example-sample-book.html"

    assert design.main(["check", str(example)]) == 0
