"""The ways through a function are counted, whatever language it's in."""

import pytest
from goblin.rescue.refactor.measure import LONGEST_LINE, OUTSIDE, Function, measure


def ways_of(path: str, text: str) -> dict[str, int]:
    """Return the ways through each function of one file."""
    return {each.name: each.ways for each in measure({path: text}).files[path]}


# Python


@pytest.mark.parametrize(
    ("body", "ways"),
    [
        ("return a", 1),
        ("if a: pass", 2),
        ("if a: pass\n    elif b: pass\n    else: pass", 3),
        ("return a if b else 1", 2),
        ("for x in a: pass", 2),
        ("while a: pass", 2),
        ("return a and b and a", 3),
        ("return [x for x in a if x if b]", 4),
        ("try: pass\n    except OSError: pass\n    except ValueError: pass", 3),
        ("match a:\n        case 1: pass\n        case _: pass", 3),
    ],
)
def test_each_choice_adds_a_way(body: str, ways: int) -> None:
    """These are the numbers that the app's own checks give later."""
    assert ways_of("app.py", f"def go(a, b):\n    {body}\n") == {"go": ways, OUTSIDE: 1}


def test_the_first_line_of_code_is_found_after_any_letter() -> None:
    """Python counts the bytes before it, and an é takes two of them."""
    text = 'NAME = "é"\ndef go(a="éé"): return a\n'

    go = measure({"app.py": text}).files["app.py"][0]

    assert go.body == text.index("return")


def test_a_function_inside_another_counts_by_itself() -> None:
    """Otherwise its choices would count twice."""
    text = (
        "def one(a):\n    if a: pass\n    async def two(b):\n        if b or a: pass\n"
    )

    assert ways_of("app.py", text) == {"one": 2, "two": 3, OUTSIDE: 1}


def test_a_function_is_found_by_its_lines() -> None:
    """The person and the next thread have to find it."""
    text = "import os\n\ndef go(a):\n    if a:\n        pass\n\nif os: pass\n"

    assert measure({"app.py": text}).files["app.py"] == [
        Function("go", 3, 5, 2),
        Function(OUTSIDE, 1, 7, 2),
    ]


# Languages with braces


@pytest.mark.parametrize(
    ("head", "name"),
    [
        ("function save(a, b)", "save"),
        ("export default async function save(a)", "save"),
        ("function* save(a)", "save"),
        ("const save = async (a) =>", "save"),
        ("export const save: React.FC<Props> = ({ a, b }) =>", "save"),
        ("const save = useCallback(async (a) =>", "save"),
        ("save: (a) =>", "save"),
        ("async save(a)", "save"),
        ("save<T>(a: T): Promise<void>", "save"),
        ("export function Save({\n  a,\n  b,\n}: Props)", "Save"),
        ("export function Save({ a }: { a: string; b: number })", "Save"),
        ("function Save({ a }, b = go(1), { c }, d)", "Save"),
        ('app.get("/x/{y}", async (a, b) =>', "a function with no name"),
        ("(function ()", "a function with no name"),
    ],
)
def test_finds_a_function_however_its_written(head: str, name: str) -> None:
    """Every builder has its own way."""
    text = f"const first = 1\nlist.map((x) => x)\n{head} {{\n  if (a) {{ go() }}\n}}\n"

    assert ways_of("src/app.tsx", text) == {name: 2, OUTSIDE: 1}


@pytest.mark.parametrize(
    ("path", "head"),
    [
        ("a.go", "func (s *Server) save(a int) (int, error)"),
        ("a.go", "func save(a int) error"),
        ("a.rs", "pub fn save(a: i32) -> i32"),
        ("a.swift", "func save(a: Int) throws -> Int"),
        ("a.kt", "fun save(a: Int): Int"),
        ("a.java", "public void save(int a) throws IOException, OddError"),
        ("a.php", "public function save($a)"),
    ],
)
def test_finds_a_function_in_other_languages(path: str, head: str) -> None:
    """Phone apps and servers are written in these."""
    assert ways_of(path, f"{head} {{\n  if (a) {{ go(a) }}\n}}\n") == {
        "save": 2,
        OUTSIDE: 1,
    }


@pytest.mark.parametrize(
    ("body", "ways"),
    [
        ("return a", 1),
        ("if (a) { b() } else if (b) { a() } else { c() }", 3),
        ("for (let i = 0; i < 3; i++) { b() }", 2),
        ("for (let i = 0; i < 3; next(i)) { b() }", 2),
        ("while (a) { b() }", 2),
        ("switch (a) {\n    case 1: b()\n    case 'x': c()\n    default: d()\n  }", 3),
        ("try { a() } catch (error) { b() }", 2),
        ("return a && b || c ?? d", 4),
        ("return a ? b : c", 2),
        ("return a?.b", 1),
        ("return (\n    <p>Free if you ask, for a while</p>\n  )", 1),
        ("go('if (a) { ' + `if (b) {`)", 1),
        ("// if (a) {\n  /* if (b) {\n */ go()", 1),
        ("return a.replace(/[{/]if (a)/g, b)", 1),
        ("return a / 2 + b / 3", 1),
        ("a.catch(b)", 1),
        ("if (go(a)) { b() }\n  const { x, y } = a\n  if (x) { y() }", 3),
    ],
)
def test_counts_choices_and_nothing_that_only_looks_like_one(
    body: str, ways: int
) -> None:
    """Words on a page, comments and patterns are full of them."""
    text = f"function save(a, b) {{\n  {body}\n}}\n"

    assert ways_of("app.js", text) == {"save": ways, OUTSIDE: 1}


def test_go_writes_its_choices_without_parentheses() -> None:
    """A call in front of the brace isn't a function."""
    text = (
        "func save(a int) {\n  if ok := try(a); ok {\n    go()\n  } else if odd(a) {\n"
        "    go()\n  }\n  for _, x := range all(a) {\n    use(x)\n  }\n}\n"
    )

    assert ways_of("main.go", text) == {"save": 4, OUTSIDE: 1}


def test_a_function_in_a_class_or_an_object_is_found() -> None:
    """What holds it isn't a function, and neither is what comes after it."""
    text = (
        "class Club extends Base(Odd) {\n  open(a) { if (a) { go() } }\n}\n"
        "const tools = {\n  shut: function () { return 1 },\n}\nif (a) { go() }\n"
    )

    found = measure({"club.ts": text}).files["club.ts"]

    assert found == [
        Function("open", 2, 2, 2),
        Function("a function with no name", 5, 5, 1),
        Function(OUTSIDE, 1, 7, 2),
    ]


def test_the_lines_of_a_function_go_from_its_brace_to_the_last_one() -> None:
    """A brace that's missing at the end doesn't lose the function."""
    text = "\nfunction one() {\n  go()\n}\n}\nfunction two(a) {\n  if (a) {\n"

    assert measure({"a.js": text}).files["a.js"] == [
        Function("one", 2, 4, 1),
        Function("two", 6, 8, 2),
        Function(OUTSIDE, 1, 7, 1),
    ]


# What isn't counted


def test_passes_over_what_isnt_the_apps_own_code() -> None:
    """Tests may be long, and a page has no functions."""
    names = ("tests/app.py", "src/app.test.ts", "page.css", "notes.md", "data.json")

    found = measure(dict.fromkeys(names, "x"))

    assert (found.files, found.unread) == ({}, [])


def test_names_what_it_cant_count() -> None:
    """A gap that nobody hears about looks like clean code."""
    found = measure(
        {
            "a.rb": "def go; end",
            "b.py": "print 'old'",
            "c.py": "x\0",
            "d.js": "x" * (LONGEST_LINE + 1),
            "e.js": "x" * LONGEST_LINE,
        }
    )

    assert found.unread == [
        "a.rb, because its language can't be counted here",
        "b.py, because Python can't read it",
        "c.py, because Python can't read it",
        "d.js, because a tool wrote or packed it",
    ]
    assert list(found.files) == ["e.js"]
