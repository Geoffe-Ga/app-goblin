"""Write a spec as a page for people.

The last line holds a fingerprint of the rest. It shows whether someone changed
the page by hand, so their words are never replaced without a question.
"""

import hashlib
import re
from collections.abc import Iterator
from pathlib import Path

from goblin.scope.words import UNIT, UNIT_MEANS
from goblin.spec.data import Feature, Size, Spec, SpecError, spec_path
from goblin.spec.facts import Fact
from goblin.spec.gaps import Gaps, not_attacked
from goblin.spec.needs import Need
from goblin.spec.stops import STOPS

LAST_LINE = "<!-- made from {} by {}, fingerprint {} -->"
MADE = re.compile(
    LAST_LINE.format(r"[\w. ]+", r"\w+\.py", "(?P<fingerprint>[0-9a-f]{16})")
)
INTRO = """\
**This isn't the plan yet.** It's the widest useful version, written that way on \
purpose. The scope slider trims it next, and nothing gets built before that.

{summary}

Features: {count}. Each one comes in five sizes, and a size holds everything in the \
ones before it. The number beside a size is a guess at how many {unit} it takes in \
all. {meaning} With every feature at its widest, that's about {widest}. App Goblin's \
picks come to about {picked}.

It builds on {sources}."""
ORIGIN_WORDS = {
    "asked": "Asked for: “{}”.",
    "needed": "Needed for it to work.",
    "added": "Added while planning.",
}
THERE_UNASKED = "It's in the app already, and nobody asked for it."
NOTHING = "Not in the app."
NOTHING_READ = "Nothing. Treat what this says about other services as a guess."


def page_path(app: Path) -> Path:
    """Return where people read an app's spec."""
    return spec_path(app).with_name("SPEC.md")


def save_page(app: Path, spec: Spec) -> Path:
    """Write the page beside its data, and return where it is.

    Raises:
        SpecError: The page there now wasn't made from data, or was changed since.
        OSError: A file can't be read or written.
    """
    path = page_path(app)
    check_page(path, spec_path(app).name)
    # Half a page would look like one that was changed by hand.
    fresh = path.with_name(f".{path.name}.new")
    try:
        fresh.write_bytes(write_page(spec).encode())
        fresh.replace(path)
    finally:
        fresh.unlink(missing_ok=True)
    return path


def check_page(path: Path, source: str) -> None:
    """Refuse to replace a page that someone changed by hand.

    Raises:
        SpecError: The page there now wasn't made from data, or was changed since.
        OSError: It can't be read.
    """
    if path.exists() and not is_as_made(path.read_bytes().decode("utf-8")):
        raise SpecError(
            f"{path} was written or changed by hand, so it wasn't replaced. Put what "
            f"it says in {source}, delete it and run this again."
        )


def write_page(spec: Spec) -> str:
    """Return the whole page."""
    parts = [
        f"# {plain(spec.title)}: the full spec",
        INTRO.format(
            summary=plain(spec.summary),
            count=len(spec.features),
            unit=UNIT,
            meaning=UNIT_MEANS,
            widest=spec.widest,
            picked=spec.picked,
            sources=" and ".join(list_sources(spec)),
        ),
    ]
    parts += write_findings(spec)
    for feature in spec.features:
        parts += _write_feature(feature)
    return finish_page(parts, "spec.json", "spec.py")


def finish_page(parts: list[str], source: str, script: str) -> str:
    """Put a page together, with its fingerprint in the last line."""
    page = "\n\n".join(parts)
    return f"{page}\n\n{LAST_LINE.format(source, script, _fingerprint(page))}\n"


def say_pick(feature: Feature) -> str:
    """Say which size the goblin would build, and why."""
    return f"App Goblin's pick is {feature.pick}. {feature.why}"


def is_as_made(text: str) -> bool:
    """Say whether a page is still just as the script wrote it."""
    page, _, last = text.replace("\r\n", "\n").strip().rpartition("\n\n")
    made = MADE.fullmatch(last)
    return made is not None and made["fingerprint"] == _fingerprint(page)


def say_origin(feature: Feature) -> str:
    """Say where a feature came from, and which size was asked for."""
    origin = ORIGIN_WORDS[feature.origin].format(plain(feature.quote))
    if feature.origin == "added" and feature.today:
        origin = THERE_UNASKED
    if feature.origin != "added":
        origin += f" {feature.asks_for} is enough for that."
    return f"{origin} Its ID is `{feature.id}`.{_say_what_it_carries(feature)}"


def list_sources(spec: Spec) -> list[str]:
    """Return a link to each page that the spec comes from."""
    decisions = ["[the decisions](DECISIONS.md)"] if spec.has_decisions else []
    return ["[the idea](IDEA.md)", *decisions]


def write_findings(spec: Spec) -> Iterator[str]:
    """Yield what was looked up for a spec, and what's still open."""
    yield from _write_facts(spec.facts)
    yield from _write_gaps(spec.gaps)


def _write_facts(facts: tuple[Fact, ...]) -> Iterator[str]:
    """Yield what was read somewhere, and what nobody knows yet."""
    known = [
        f"- {plain(fact.question)} {plain(fact.answer)} "
        f"*(source: {plain(fact.source)}, read {fact.read})*"
        for fact in facts
        if fact.is_known
    ]
    yield "## What was looked up"
    yield "\n".join(known) or NOTHING_READ
    if unknown := [say_unknown(fact) for fact in facts if not fact.is_known]:
        yield "## Not known yet"
        yield "\n".join(f"- {plain(line)}" for line in unknown)


def _write_gaps(gaps: Gaps) -> Iterator[str]:
    """Yield what an attack found and nobody fixed, and which attack never ran."""
    lines = [plain(gap) for side in gaps.values() for gap in side]
    if missing := not_attacked(gaps):
        lines.append(f"Nobody has looked yet for: {', '.join(missing)}.")
    if lines:
        yield "## Known gaps"
        yield "\n".join(f"- {line}" for line in lines)


def say_unknown(fact: Fact) -> str:
    """Return a question that's open, with the guess if there is one."""
    guess = f" The guess is: {fact.answer}" if fact.answer else ""
    return f"{fact.question}{guess}"


def _write_feature(feature: Feature) -> Iterator[str]:
    """Yield the parts of the page about one feature."""
    yield f"## {plain(feature.name)}"
    yield say_origin(feature)
    yield plain(say_pick(feature))
    if feature.today:
        files = ", ".join(f"`{plain(each)}`" for each in feature.today.seen_in)
        yield f"In the app today: {feature.today.size}, as {files} shows."
    if feature.needs:
        yield "\n".join(_write_need(feature, need) for need in feature.needs)
    yield "\n".join(
        line
        for stop, size in zip(STOPS, feature.sizes, strict=True)
        for line in _write_size(stop, size)
    )


def _write_need(feature: Feature, need: Need) -> str:
    """Say what a feature needs from another one, which goes by its ID."""
    return (
        f"- **From {need.since},** {plain(feature.name)} needs `{need.feature}` at "
        f"{need.at_least} or higher. {plain(need.why)}"
    )


def _say_what_it_carries(feature: Feature) -> str:
    """Name the answers, the decisions and the goblin's own choices behind it."""
    names = ", ".join(f"`{name}`" for name in feature.carries_out)
    carries = f" It carries out {names}." if names else ""
    # decide/defaults.py looks for this form, to see that each one is listed.
    own = ", ".join(f"(default: `{name}`)" for name in feature.rests_on)
    return f"{carries} App Goblin chose by itself: {own}." if own else carries


def _write_size(stop: str, size: Size) -> Iterator[str]:
    """Yield the lines about one size."""
    yield f"- **{stop}, {size.issues}:** {plain(' '.join(size.adds) or NOTHING)}"
    yield from (f"  - Done means: {plain(line)}" for line in size.done)
    if size.risk:
        yield f"  - Risk: {plain(size.risk)}"


def plain(words: str) -> str:
    """Keep words from opening a comment, which would hide the rest of the page."""
    return re.sub(r"<(?=[!?/a-zA-Z])", r"\\<", words)


def _fingerprint(page: str) -> str:
    """Return a short name for exactly these words."""
    return hashlib.sha256(page.encode()).hexdigest()[:16]
