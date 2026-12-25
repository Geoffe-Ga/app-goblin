"""Read the brief that a person pastes back from the scope slider.

The page writes it for any Claude to follow. Here only the size of each feature and
the person's own notes count. The rest comes from the spec, so words that changed on
the way can't change the plan. A line the page didn't write is handed back.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace

from goblin.decide.sheet import ID
from goblin.scope.choices import Choice, Scope
from goblin.scope.words import UNIT
from goblin.spec.data import Feature, Spec, SpecError
from goblin.spec.page import version_of, write_page
from goblin.spec.slider_export import export_sizes
from goblin.spec.stops import STOPS

START = re.compile(rf"<!--\s*scope-slider-choices sheet={ID}\s*-->")
FENCE = re.compile(r"`{3,}text")
WORK = re.compile(r"- Work: .*, version ([0-9a-f]+)")
MOVED_FEATURE = re.compile(r"### \d+\. (.+)")
NOTE = "Reviewer note: "
CHOSEN_TOTAL = re.compile(rf"\| {UNIT} \|[^|]*\|[^|]*\| ([\d,]+) \|[^|]*\|")

TOP = ""
ASK = "## The original ask"
TOTALS = "## Estimated size"
MOVED = "## Changes to make"
UNTOUCHED = "## Not touched by the reviewer"
KEPT = "## Keep exactly as they are"
NOTES = "## Reviewer notes"
BROKEN = "## Cuts that break something kept"
SCALE = "## The scale"
STEPS = "## How to apply this"
# What the page writes in each part, apart from what the person chose and wrote.
PAGES_OWN = {
    TOP: r"# Resize the scope of: .*|The reviewer compared .*|- (Source|Work): .*",
    ASK: "",
    TOTALS: r"These are estimates.*|\|.*\|",
    MOVED: r"None\. The reviewer .*|- (Estimated impact|Origin|Against the ask|Where"
    r"|What the plan has|What exists now|Risk the reviewer accepted"
    r"|Risk at this size): .*",
    # Which cuts break something is worked out again from the spec.
    BROKEN: r"Ask the reviewer which way out .*|- .* Ways out: .*",
    KEPT: "",
    UNTOUCHED: r"These stand at the size they started with\. .*",
    NOTES: "",
    SCALE: r"\d+\. .*",
    STEPS: r"\d+\. .*",
}
COPY_AGAIN = "Ask them to copy it again."
NO_BRIEF = (
    "This isn't a brief from the scope slider. One starts with "
    "<!-- scope-slider-choices."
)
TWO_BRIEFS = "There are two briefs here. Save one at a time."
NO_VERSION = "The brief doesn't say which version of the spec it's about."


@dataclass(frozen=True)
class Brief:
    """The choices in a brief, and each line that the page didn't write."""

    scope: Scope
    rest: tuple[str, ...]


@dataclass
class _Part:
    """The lines under one heading, and the ones inside a fence there."""

    lines: list[str] = field(default_factory=list)
    fenced: list[str] = field(default_factory=list)


@dataclass
class _Reading:
    """What was found so far: a choice for each ID, and the lines left over."""

    choices: dict[str, Choice] = field(default_factory=dict)
    rest: list[str] = field(default_factory=list)

    def add(self, choice: Choice) -> None:
        """Keep one choice, unless the feature has one already."""
        if choice.feature.id in self.choices:
            raise SpecError(f"{choice.feature.name} is in the brief twice.")
        self.choices[choice.feature.id] = choice


def read_brief(text: str, spec: Spec) -> Brief:
    """Return the size chosen for each feature.

    Raises:
        SpecError: It's about another version of the spec, or it isn't whole.
    """
    before, lines = _find_start(text)
    parts = _split(lines)
    version = version_of(write_page(spec))
    _check_version(parts[TOP], version)
    found = _Reading()
    _read_moved(parts.get(MOVED, _Part()).lines, spec, found)
    _read_kept(parts.get(KEPT, _Part()).lines, spec, found)
    _read_untouched(parts.get(UNTOUCHED, _Part()).lines, found)
    if missing := [each.name for each in spec.features if each.id not in found.choices]:
        raise SpecError(f"The brief says nothing about {_list(missing)}. {COPY_AGAIN}")
    scope = Scope(
        spec=spec,
        version=version,
        choices=tuple(found.choices[each.id] for each in spec.features),
        note="\n".join(parts.get(NOTES, _Part()).fenced).strip(),
    )
    _check_total(parts.get(TOTALS, _Part()).lines, scope)
    rest = [*before, *_find_rest(parts), *found.rest]
    return Brief(scope, tuple(line for line in rest if line))


def _find_start(text: str) -> tuple[list[str], list[str]]:
    """Return the lines before the brief, and the ones in it."""
    lines = [line.strip() for line in text.splitlines()]
    for number, line in enumerate(lines):
        if START.fullmatch(line):
            return lines[:number], lines[number + 1 :]
    raise SpecError(NO_BRIEF)


def _split(lines: list[str]) -> dict[str, _Part]:
    """Sort the lines by the heading they're under.

    Words inside a fence are the person's own, so a heading there is no heading.
    """
    part = _Part()
    parts = {TOP: part}
    fence = ""
    for line in lines:
        if fence:
            if line == fence:
                fence = ""
            else:
                part.fenced.append(line)
        elif FENCE.fullmatch(line):
            fence = line.removesuffix("text")
        elif START.fullmatch(line):
            raise SpecError(TWO_BRIEFS)
        elif line in PAGES_OWN and line not in parts:
            part = parts[line] = _Part()
        else:
            part.lines.append(line)
    if fence or STEPS not in parts:
        raise SpecError(f"The brief is cut off before its end. {COPY_AGAIN}")
    return parts


def _check_version(top: _Part, version: str) -> None:
    """Refuse choices about another spec, because its sizes meant something else."""
    found = next(filter(None, map(WORK.fullmatch, top.lines)), None)
    if found is None:
        raise SpecError(NO_VERSION)
    if found[1] != version:
        raise SpecError(
            f"These choices are about version {found[1]} of the spec, and it's "
            f"{version} now. A size may mean something else, so make the slider again "
            "and ask them to choose again."
        )


def _read_moved(lines: list[str], spec: Spec, found: _Reading) -> None:
    """Read each feature that doesn't stay at the size it has now."""
    headings = {
        _heading(feature, spec.now(feature), stop): (feature, stop)
        for feature in spec.features
        for stop in STOPS
        if stop != spec.now(feature)
    }
    after = "What must exist after" if spec.is_in_code else "What the plan must have"
    for block in _blocks(lines):
        heading = MOVED_FEATURE.fullmatch(block[0])
        own: set[str] = set()
        if heading:
            if heading[1] not in headings:
                raise SpecError(f'The spec has nothing that fits "{block[0]}".')
            choice = _read_block(block, *headings[heading[1]])
            found.add(choice)
            words = f"- {after}: {_scope(choice.feature, choice.stop)}"
            own = {block[0], f"- {NOTE}{choice.note}", words}
        rest = [line for line in block if line not in own]
        found.rest += _not_the_pages(MOVED, rest)


def _heading(feature: Feature, now: str, stop: str) -> str:
    """Return the page's heading for a feature that gets another size."""
    verb = "CUT" if STOPS.index(stop) < STOPS.index(now) else "EXPAND"
    return f"{verb} {feature.name}: {_place(now)} to {_place(stop)}"


def _read_block(block: list[str], feature: Feature, stop: str) -> Choice:
    """Return the choice in the lines about one feature."""
    notes = (line for line in block if line.startswith(f"- {NOTE}"))
    return Choice(feature, stop, next(notes, "").removeprefix(f"- {NOTE}"))


def _blocks(lines: list[str]) -> Iterator[list[str]]:
    """Yield the lines about each feature, after any that come before the first."""
    block: list[str] = []
    for line in lines:
        if MOVED_FEATURE.fullmatch(line) and block:
            yield block
            block = []
        block.append(line)
    if block:
        yield block


def _read_kept(lines: list[str], spec: Spec, found: _Reading) -> None:
    """Read each feature that stays at the size it has now."""
    known = {
        f"- {feature.name}: {_place(stop)}. {_scope(feature, stop)}": (feature, stop)
        for feature in spec.features
        for stop in [spec.now(feature)]
    }
    for line in lines:
        # The words before it are looked up whole, so a note can hold this too.
        starts = [line, *(line[: at.start()] for at in re.finditer(f" {NOTE}", line))]
        start = next((each for each in starts if each in known), None)
        if start is None:
            found.rest.append(line)
        else:
            note = line.removeprefix(start).removeprefix(f" {NOTE}")
            found.add(Choice(*known[start], note))


def _read_untouched(lines: list[str], found: _Reading) -> None:
    """Mark each feature that stands where its slider started."""
    known = {
        f"- {choice.feature.name}: {_place(choice.stop)}": choice
        for choice in found.choices.values()
    }
    for line in _not_the_pages(UNTOUCHED, lines):
        if line in known:
            choice = known[line]
            found.choices[choice.feature.id] = replace(choice, is_chosen=False)
        else:
            found.rest.append(line)


def _place(stop: str) -> str:
    """Name a size the way the page does, with its place on the scale."""
    return f"{stop} ({STOPS.index(stop) + 1} of {len(STOPS)})"


def _scope(feature: Feature, stop: str) -> str:
    """Return the words that the slider showed for a size."""
    return str(export_sizes(feature)[STOPS.index(stop)]["scope"])


def _check_total(lines: list[str], scope: Scope) -> None:
    """Compare the sizes with the total that the person saw on the page."""
    seen = next(filter(None, map(CHOSEN_TOTAL.fullmatch, lines)), None)
    if seen is None:
        raise SpecError(f"The brief doesn't say how big it is. {COPY_AGAIN}")
    if int(seen[1].replace(",", "")) != scope.issues:
        raise SpecError(
            f"The page said {seen[1]} {UNIT}, and the sizes in the brief come to "
            f"{scope.issues}. Part of it changed on the way. {COPY_AGAIN}"
        )


def _find_rest(parts: dict[str, _Part]) -> Iterator[str]:
    """Yield the lines that the page didn't write, outside the choices."""
    for heading, part in parts.items():
        # The page itself writes a fence in these two parts only.
        if heading not in {ASK, NOTES}:
            yield from part.fenced
        if heading not in {MOVED, KEPT, UNTOUCHED}:
            yield from _not_the_pages(heading, part.lines)


def _not_the_pages(heading: str, lines: list[str]) -> list[str]:
    """Return the lines that the page doesn't write under this heading."""
    return [line for line in lines if not re.fullmatch(PAGES_OWN[heading], line)]


def _list(names: list[str]) -> str:
    """Write names the way a person would."""
    return " and ".join(names)
