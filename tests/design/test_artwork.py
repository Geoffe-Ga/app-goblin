"""A picture is light enough and readable, and pages say what each one shows."""

import struct
from pathlib import Path

import design
import pytest
from goblin.design.artwork import MOST_BYTES, check_picture
from goblin.design.drawings import HEADER, draw_all
from goblin.design.kit import make_kit
from goblin.design.marks import (
    BOTH,
    DECORATION,
    NO_ALT,
    NO_MARK,
    NOT_WORDS,
    UNREADABLE,
    check_marks,
)
from goblin.design.png import RGB, RGB_ALPHA

from tests.design.pictures import make_png

WEBP = b"RIFF\0\0\0\0WEBPVP8 "
JPEG_TOP = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc4\x00\x02"


def save(folder: Path, held: bytes | str, name: str = "picture") -> Path:
    """Save a file and return where it is."""
    path = folder / name
    path.write_bytes(held.encode() if isinstance(held, str) else held)
    return path


def look(*words: object) -> int:
    """Run the command."""
    return design.main(["look", *map(str, words)])


def heavy(top: bytes, size: int = 4_000_000) -> bytes:
    """Return a picture that's this many bytes long."""
    return top + bytes(size - len(top))


def png(wide: int, high: int) -> bytes:
    """Return the first part of a PNG with this size."""
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", wide, high)


def jpeg(wide: int, high: int, kind: int = 0xFFC2) -> bytes:
    """Return a JPEG up to its size, with two other parts in front of it."""
    return JPEG_TOP + struct.pack(">HHBHH", kind, 17, 8, high, wide)


def test_a_picture_of_four_megabytes_is_refused_with_a_smaller_size(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person hears what to do, and not only that it's too big."""
    assert look(save(tmp_path, heavy(png(4032, 3024)), "salon.png")) == 1

    assert capsys.readouterr().err == (
        "salon.png is 4.0 MB, and people on a phone would wait for it. "
        "Save it at 1,600 by 1,200 pixels, as WebP, and under 400 KB.\n"
    )


@pytest.mark.parametrize(
    ("top", "advice"),
    [
        (jpeg(3000, 4000), "Save it at 1,200 by 1,600 pixels"),
        (jpeg(20_000, 2), "Save it at 1,600 by 1 pixels"),
        (jpeg(3200, 1600, 0xFFC0), "Save it at 1,600 by 800 pixels"),
        (jpeg(3200, 1600, 0xFFCF), "Save it at 1,600 by 800 pixels"),
        (b"GIF87a" + struct.pack("<HH", 3200, 900), "Save it at 1,600 by 450 pixels"),
        (b"GIF89a" + struct.pack("<HH", 1600, 900), "Its 1,600 by 900 pixels are fine"),
        (png(0, 5), "at most 1,600 pixels wide"),
        (JPEG_TOP, "at most 1,600 pixels wide"),
        (WEBP, "at most 1,600 pixels wide"),
        (b"\0\0\0\x1cftypavif", "at most 1,600 pixels wide"),
        (b"\0\0\0\x1cftypavis", "at most 1,600 pixels wide"),
        (b"<svg><image/></svg>", "at most 1,600 pixels wide"),
    ],
)
def test_each_kind_of_picture_gets_advice(
    top: bytes, advice: str, tmp_path: Path
) -> None:
    """One that hides its size still gets a size to stay under."""
    (problem,) = check_picture(save(tmp_path, heavy(top)))

    assert advice in problem


def test_the_size_is_known_even_when_the_file_ends_early(tmp_path: Path) -> None:
    """A cut-off file shouldn't end in an error nobody understands."""
    (problem,) = check_picture(save(tmp_path, bytes([255, 216, 255]) * MOST_BYTES))

    assert "at most 1,600 pixels wide" in problem


def test_a_light_picture_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Right at the limit is still fine, however many pixels it has."""
    path = save(tmp_path, heavy(png(4000, 3000), MOST_BYTES))

    assert look(path) == 0
    assert capsys.readouterr().out.startswith("Everything passes.\nNot checked:")


def drawing(inside: str, root: str = "") -> str:
    """Return an SVG with a comment at the top, like ours have."""
    return f"<!-- Made. -->\n<svg {root}>{inside}</svg>"


def words_on(folder: Path, held: bytes | str, dark: str | None = None) -> list[str]:
    """Return what's wrong with dark gray words on a picture."""
    return [*check_picture(save(folder, held), "#222222", dark)]


def test_words_have_to_be_readable_on_every_color_of_a_drawing(tmp_path: Path) -> None:
    """The worst one is named, because that's where the words get lost."""
    held = drawing('<path fill="#fff"/><path fill="#777"/><path fill="#333"/>')

    assert words_on(tmp_path, held) == [
        "picture: #222222 words on #333333 are 1.25 to 1, and they need 4.5. "
        "Put the words beside the picture, or on a panel of one color."
    ]
    assert not words_on(tmp_path, drawing('<path fill="none" stroke="white"/>'))


@pytest.mark.parametrize(
    ("inside", "root", "is_black"),
    [
        ('<path fill="white"/><path d="M0 0h9"/>', "", True),
        ('<path fill="white"/><path d="M0 0h9"/>', 'fill="none"', False),
        ('<style>.a{fill:white}</style><path class="a"/>', "", False),
        ('<style>.a{fill:black}</style><path class="a"/>', "", True),
    ],
)
def test_a_shape_without_a_color_is_black(
    inside: str, root: str, is_black: bool, tmp_path: Path
) -> None:
    """That's what a browser makes of it."""
    problems = words_on(tmp_path, drawing(inside, root))

    assert ["on #000000" in problem for problem in problems] == [True] * is_black


@pytest.mark.parametrize(
    "inside",
    [
        '<image href="photo.jpg"/>',
        '<path fill="white" opacity=".5"/>',
        '<path fill="#ffffff80"/>',
        '<path fill="tomato"/>',
        '<path fill="currentColor"/>',
        "",
    ],
)
def test_says_when_the_colors_cant_be_known(inside: str, tmp_path: Path) -> None:
    """Silence would read as a pass."""
    (problem,) = words_on(tmp_path, drawing(inside))

    assert problem.startswith("picture: nobody can tell whether words on it")


def test_dark_mode_is_measured_with_the_words_it_has(tmp_path: Path) -> None:
    """The same words turn light there, and so do these."""
    held = drawing(
        "<style>.a{fill:#ffffff}\n"
        "@media (prefers-color-scheme: dark) {.a{fill:#111111} .b{fill:#222222}}"
        '</style><path class="a"/>'
    )

    assert not words_on(tmp_path, held, "#eeeeee")
    (asked,) = words_on(tmp_path, held)
    assert asked.endswith("--words-in-dark.")
    (hard,) = words_on(tmp_path, held, "#333333")
    assert "#333333 words on #222222 are 1.25 to 1 in the dark" in hard


def test_a_photo_passes_with_a_few_odd_pixels_and_no_more(tmp_path: Path) -> None:
    """One dark pixel in a hundred is an edge. Two are part of the picture."""
    light, dark = (255, 255, 255), (60, 60, 60)
    hidden = (0, 0, 0, 0)

    assert not words_on(tmp_path, make_png([[light] * 99 + [dark]], RGB))
    (problem,) = words_on(tmp_path, make_png([[light] * 98 + [dark] * 2], RGB))
    assert "#222222 words on #3c3c3c are 1.44 to 1," in problem
    see_through = make_png([[(*light, 255), hidden]], RGB_ALPHA)
    assert not words_on(tmp_path, see_through)


def test_says_which_pictures_it_cant_open(tmp_path: Path) -> None:
    """A JPEG would need a program that not every computer has."""
    (problem,) = words_on(tmp_path, jpeg(8, 8))
    assert "only PNG and SVG pictures can be measured" in problem
    (damaged,) = words_on(tmp_path, png(8, 8))
    assert damaged == "picture: The picture is damaged or cut off. Ask for it again."


@pytest.mark.parametrize(
    ("tag", "problem"),
    [
        ('<img src="a.png" alt="Two chairs by a window">', None),
        ('<img src="a.png" alt="">', None),
        ("<img src='a.png' alt=''/>", None),
        ('<img src={chairs} alt={t("Two chairs")} />', None),
        ('<img src={chairs} alt={"Two chairs"} />', None),
        ('<img src={chairs} alt={""} />', None),
        ("<img src={chairs} alt={ '' } />", None),
        ('<img src={chairs} alt={"image"} />', NOT_WORDS.format("image")),
        ('<img src={chairs} alt={""} title="Two chairs" />', BOTH),
        ('<img :src="chairs" :alt="words">', None),
        ('<img onLoad={() => { if (a > b) { go({x: 1}) } }} alt="" />', None),
        ("<img onLoad={() => { if (a > b) { go({x: 1}) } }} />", NO_ALT),
        ('<Image src="a.png" />', NO_ALT),
        ('<img src="a.png alt="">', UNREADABLE),
        ('<img src="a.png" data-alt="Two chairs">', NO_ALT),
        ('<img src="a.png" alt="Photo">', NOT_WORDS.format("Photo")),
        ('<img src="a.png" alt="art/a.png">', NOT_WORDS.format("art/a.png")),
        ('<img src="a.png" alt="" title="Two chairs">', BOTH),
        ('<img src="a.png" aria-hidden="true">', None),
        ('<img src="a.png" role="presentation" alt="Two chairs">', BOTH),
        ('<img src="a.png" role="none" alt="">', None),
        ('<img src="/art/header.svg" alt="Hills">', DECORATION),
        ('<img src="/art/header.svg" alt="">', None),
        ('<svg><use href="icons.svg#home"/></svg>', NO_MARK),
        ('<svg role="img" aria-label="Home"><use href="#home"/></svg>', None),
        ('<svg role="img"><title>Home</title></svg>', None),
        ('<svg role="img"/><title>Home</title>', NO_MARK),
        ('<svg aria-label="Home"></svg>', NO_MARK),
        ('<svg role="img" aria-label="icon"></svg>', NOT_WORDS.format("icon")),
        ('<svg aria-hidden="true"><path/></svg>', None),
        ('<svg aria-hidden="true" aria-label="Home"></svg>', BOTH),
        ('<!-- <img src="old.png"> -->', None),
    ],
)
def test_decoration_is_marked_and_everything_else_has_words(
    tag: str, problem: str | None, tmp_path: Path
) -> None:
    """Without a mark, a screen reader reads the name of the file."""
    page = save(tmp_path, f"<!--\n\n-->\n<p>{tag}</p>", "index.html")

    found = [f"index.html, line 4: {problem}"] if problem else []
    assert [*check_marks(page)] == found


def test_says_what_to_write_for_each(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whoever reads this may never have heard of alt."""
    assert look(save(tmp_path, "<img>\n<svg></svg>", "index.html")) == 1

    assert capsys.readouterr().err == (
        "index.html, line 1: This picture has no alt. Say what it shows, or write "
        'alt="" if it only decorates.\n'
        'index.html, line 2: This drawing has no words. Give it role="img" and an '
        'aria-label, or aria-hidden="true" if it only decorates.\n'
    )


def test_our_own_pictures_pass_as_they_are(tmp_path: Path) -> None:
    """The HTML that comes with them passes too."""
    drawings = draw_all(make_kit("#ffd400", "#0a2540"), "Sample salon")
    page = save(tmp_path, "\n".join(each.use for each in drawings), "index.html")
    files = [save(tmp_path, each.markup, each.file) for each in drawings]

    assert look(page, *files) == 0
    (header,) = (path for path in files if path.name == HEADER)
    assert look(header, "--words", "#ffd400", "--words-in-dark", "#ffd400") == 1


@pytest.mark.parametrize("held", ["Just words.", b"\0\0\0\x1cftypheic<"])
def test_refuses_a_file_that_isnt_a_page_or_a_picture(
    held: bytes | str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A phone's own photos don't show in every browser."""
    assert look(save(tmp_path, held, "chairs.heic")) == 1

    assert capsys.readouterr().err.startswith("chairs.heic is no page, and no picture")


def test_refuses_a_color_it_cant_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A typing mistake shouldn't pass for a color."""
    with pytest.raises(SystemExit):
        look(save(tmp_path, png(8, 8)), "--words", "red")

    assert "write the color like #1a2b3c" in capsys.readouterr().err
