"""Write the plan: the spec at the chosen sizes, and a page about the choices."""

from collections.abc import Iterator
from pathlib import Path

from goblin.decide.page import write_data, write_together
from goblin.scope.choices import Choice, Scope, as_data, scope_path
from goblin.scope.needs import find_breaks, find_waiting
from goblin.scope.words import UNIT, UNIT_MEANS, count
from goblin.spec.page import (
    check_page,
    finish_page,
    list_sources,
    page_path,
    plain,
    say_origin,
    write_findings,
)
from goblin.spec.stops import STOPS

SCRIPT = "scope.py"
PLAN_INTRO = """\
**This is the plan.** It holds the size chosen for each feature on the scope slider, \
about {work} in all. Each piece becomes one issue, and every number is a guess. \
Nothing outside this page gets built.

{summary}

It builds on {sources} and [the scope](SCOPE.md). What was looked up and the known \
gaps are about the full spec, so one can be about something that was cut."""
BUILT_INTRO = """\
The app is there already, so what's left to build is about {work}. What it does \
today is marked in the spec."""
LEAVING_INTRO = (
    "The app does this today, and the sizes you chose leave it out. People may be "
    "using it, so each one goes only after your yes to that change."
)
CUT_INTRO = "These are cut on purpose. Nobody adds one back without your yes."
CHANGED = "changed since"
CHANGED_INTRO = (
    f'Where it says "{CHANGED}", the sizes of that feature changed after this one was '
    "chosen. [The spec](SPEC.md) says what it holds now."
)
HOLD = "on hold"
HOLD_INTRO = """\
These are in the plan, and nobody starts on them before you say so. They come to \
about {work}. No issue is filed for them until then."""
PICK, AS_IT_IS = "App Goblin's pick", "as it is today"
START_INTRO = (
    'Where it says "{start}", nobody touched that slider. A yes to this page covers '
    "those sizes too."
)
SCOPE_INTRO = """\
The size chosen for each feature on the scope slider. [The spec](SPEC.md) says what \
each one holds, and what isn't in this version. {meaning}"""


def save_plan(app: Path, scope: Scope, *, by_hand: bool = False) -> None:
    """Write SPEC.md, SCOPE.md and the choices as data.

    by_hand means that the scope was just read from a SCOPE.md that someone wrote,
    so that page can go.

    Raises:
        SpecError: Someone changed one of the pages by hand.
        OSError: A file can't be read or written.
    """
    spec_page = page_path(app)
    scope_page = spec_page.with_name("SCOPE.md")
    check_page(spec_page, "spec.json")
    if not by_hand:
        check_page(scope_page, "a note on the slider")
    write_together(
        {
            spec_page: write_plan(scope),
            scope_page: write_scope(scope),
            scope_path(app): write_data(as_data(scope)),
        }
    )


def write_plan(scope: Scope) -> str:
    """Return the spec with only the chosen sizes in it."""
    parts = [
        f"# {plain(scope.spec.title)}: the spec",
        PLAN_INTRO.format(
            work=count(scope.issues),
            summary=plain(scope.spec.summary),
            sources=", ".join(list_sources(scope.spec)),
        ),
    ]
    parts += _say_what_is_built(scope)
    parts += _write_holds(scope)
    parts += write_findings(scope.spec)
    for choice in scope.choices:
        if choice.is_in:
            parts += _write_feature(choice)
    if leaving := list_leaving(scope):
        parts += ["## What leaves the app", LEAVING_INTRO, _bullets(leaving)]
    if cuts := "\n".join(_write_cuts(scope)):
        parts += ["## Not in this version", CUT_INTRO, cuts]
    return finish_page(parts, "spec.json and scope.json", SCRIPT)


def write_scope(scope: Scope) -> str:
    """Return the page with the choices, their risks and the person's notes."""
    start = say_start(scope)
    rows = [
        f"| {cell(each.feature.name)} | {_say_size(each, start)} "
        f"| {each.size.issues} |"
        for each in scope.choices
    ]
    table = [f"| Feature | Size | {UNIT.capitalize()} |", "|---|---|---|", *rows]
    parts = [
        f"# {plain(scope.spec.title)}: the scope",
        SCOPE_INTRO.format(meaning=UNIT_MEANS),
        "\n".join([*table, f"| **Total, about** |  | **{scope.issues}** |"]),
    ]
    if list_untouched(scope):
        parts.append(START_INTRO.format(start=start))
    if list_changed(scope):
        parts.append(CHANGED_INTRO)
    parts += _say_what_is_built(scope)
    parts += _write_holds(scope)
    if short := list_short(scope):
        parts += ["## What falls short of what you asked for", _bullets(short)]
    if leaving := list_leaving(scope):
        parts += ["## What leaves the app", LEAVING_INTRO, _bullets(leaving)]
    if breaks := list_breaks(scope):
        parts += ["## What these sizes break", _bullets(breaks)]
    if risks := list_risks(scope):
        parts += ["## What these sizes leave open", _bullets(risks)]
    if notes := [*_write_notes(scope)]:
        parts += ["## What you wrote", *notes]
    return finish_page(parts, "spec.json and scope.json", SCRIPT)


def say_start(scope: Scope) -> str:
    """Say what a size is that nobody chose."""
    return AS_IT_IS if scope.spec.is_in_code else PICK


def list_leaving(scope: Scope) -> list[str]:
    """Say what the app does today and won't anymore."""
    return [
        f"{choice.feature.name}: {line}"
        for choice in scope.choices
        for size in choice.leaving
        for line in size.adds
    ]


def list_short(scope: Scope) -> list[str]:
    """Name each size that's smaller than what they asked for, or than it needs."""
    return [
        f"{choice.feature.name}: {choice.stop}, and the ask needs "
        f"{choice.feature.asks_for}"
        for choice in scope.choices
        if STOPS.index(choice.stop) < STOPS.index(choice.feature.asks_for)
    ]


def list_untouched(scope: Scope) -> list[str]:
    """Name each size that nobody chose, with its feature's ID."""
    return [
        f"{each.feature.name} ({each.feature.id}): {each.stop}"
        for each in scope.choices
        if not each.is_chosen
    ]


def list_holds(scope: Scope) -> list[str]:
    """Name each feature that waits for the person's word, and until when."""
    return [
        f"{each.feature.name} ({each.feature.id}): {each.waits}"
        for each in scope.choices
        if each.is_on_hold
    ]


def _write_holds(scope: Scope) -> Iterator[str]:
    """Yield the part about what waits, when anything does."""
    if waiting := list_holds(scope):
        work = count(sum(each.to_build for each in scope.choices if each.is_on_hold))
        yield "## What waits for your word"
        yield HOLD_INTRO.format(work=work)
        yield _bullets([*waiting, *find_waiting(scope)])


def list_changed(scope: Scope) -> list[str]:
    """Name each size whose feature got other sizes after it was chosen."""
    return [
        f"{each.feature.name} ({each.feature.id}): {each.stop}"
        for each in scope.choices
        if each.is_changed
    ]


def list_breaks(scope: Scope) -> list[str]:
    """Say which cuts break something that's kept, with both ways out."""
    return [f"{each.describe()} {each.ways_out()}" for each in find_breaks(scope)]


def list_risks(scope: Scope) -> list[str]:
    """Say what each chosen size leaves open."""
    return [
        f"{each.feature.name} at {each.stop}: {each.size.risk}"
        for each in scope.choices
        if each.size.risk
    ]


def list_open_notes(scope: Scope) -> list[str]:
    """Return what the person wrote and nobody settled yet, line by line."""
    beside = [
        f"{each.feature.name}: {each.note}"
        for each in scope.choices
        if each.note and not each.settled
    ]
    below = [] if scope.settled else filter(None, scope.note.splitlines())
    return [*beside, *below]


def _write_notes(scope: Scope) -> Iterator[str]:
    """Yield what the person wrote, and what was done about it."""
    beside = [
        f"{each.feature.name}: {each.note}{_say_settled(each.settled)}"
        for each in scope.choices
        if each.note
    ]
    if beside:
        yield _bullets(beside)
    if scope.note:
        yield "\n".join(f"> {plain(line)}".rstrip() for line in scope.note.splitlines())
    if scope.settled:
        yield plain(_say_settled(scope.settled).strip())


def _say_settled(how: str) -> str:
    """Say what was done about a note, if anything was."""
    return f" **Settled:** {how}" if how else ""


def _say_what_is_built(scope: Scope) -> Iterator[str]:
    """Say how much is still to build, when the app is there already."""
    if scope.spec.is_in_code:
        work = count(sum(choice.to_build for choice in scope.choices))
        yield BUILT_INTRO.format(work=work)


def _say_size(choice: Choice, start: str) -> str:
    """Name a size, and say when nobody chose it or it changed since."""
    said = choice.stop if choice.is_chosen else f"{choice.stop}, {start}"
    marks = ((CHANGED, choice.is_changed), (HOLD, choice.is_on_hold))
    return ", ".join([said, *(mark for mark, holds in marks if holds)])


def _write_feature(choice: Choice) -> Iterator[str]:
    """Yield the parts about one feature that's in the plan."""
    yield f"## {plain(choice.feature.name)}"
    size = f"**{choice.stop}, about {count(choice.size.issues)}.**"
    yield f"{size} {say_origin(choice.feature)}"
    if choice.is_on_hold:
        yield f"**On hold:** {plain(choice.waits)}"
    yield _bullets(
        [
            f"{line} *(in the app today)*" if size in choice.there else line
            for size in choice.kept
            for line in size.adds
        ]
    )
    yield "**Done means:**"
    yield _bullets([line for size in choice.kept for line in size.done])
    if choice.size.risk:
        yield f"**What this leaves open:** {plain(choice.size.risk)}"


def _write_cuts(scope: Scope) -> Iterator[str]:
    """Yield what each bigger size would have added, one line for each feature."""
    for choice in scope.choices:
        if adds := " ".join(line for size in choice.cut for line in size.adds):
            whole = "" if choice.is_in or choice.leaving else ", all of it"
            yield f"- **{plain(choice.feature.name)}**{whole}: {plain(adds)}"


def _bullets(lines: list[str]) -> str:
    """Return a list for people to read."""
    return "\n".join(f"- {plain(line)}" for line in lines)


def cell(words: str) -> str:
    """Keep words from starting another column."""
    return plain(words).replace("|", "\\|")
