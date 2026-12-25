"""Write a spec as a page for people.

The last line holds a fingerprint of the rest. It shows whether someone changed
the page by hand, so their words are never replaced without a question.
"""

import hashlib
import re
from collections.abc import Iterator
from pathlib import Path

from goblin.spec.data import STOPS, Feature, Size, Spec, SpecError, spec_path
from goblin.spec.facts import Fact
from goblin.spec.gaps import Gaps, not_attacked

LAST_LINE = "<!-- made from {} by spec.py, fingerprint {} -->"
INTRO = """\
**This isn't the plan yet.** It's the widest useful version, written that way on \
purpose. The scope slider trims it next, and nothing gets built before that.

{summary}

Features: {count}. Each one comes in five sizes, and a size holds everything in the \
ones before it. The number beside a size is a guess at how many issues it takes in \
all. An issue is one small piece of work. With every feature at its widest, that's \
about {issues}. App Goblin's picks come to about {picked}.

It builds on [the idea](IDEA.md) and [the decisions](DECISIONS.md)."""
ORIGIN_WORDS = {
    "asked": "Asked for: “{}”.",
    "needed": "Needed for it to work.",
    "added": "Added while planning.",
}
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
    if path.exists() and not is_as_made(path.read_bytes().decode("utf-8")):
        raise SpecError(
            f"{path} was written or changed by hand, so it wasn't replaced. Put what "
            f"it says in {spec_path(app).name}, delete it and run this again."
        )
    # Half a page would look like one that was changed by hand.
    fresh = path.with_name(f".{path.name}.new")
    try:
        fresh.write_bytes(write_page(spec).encode())
        fresh.replace(path)
    finally:
        fresh.unlink(missing_ok=True)
    return path


def write_page(spec: Spec) -> str:
    """Return the whole page."""
    parts = [
        f"# {_plain(spec.title)}: the full spec",
        INTRO.format(
            summary=_plain(spec.summary),
            count=len(spec.features),
            issues=spec.widest,
            picked=spec.picked,
        ),
    ]
    parts += _write_facts(spec.facts)
    parts += _write_gaps(spec.gaps)
    for feature in spec.features:
        parts += _write_feature(feature)
    page = "\n\n".join(parts)
    return f"{page}\n\n{LAST_LINE.format('spec.json', _fingerprint(page))}\n"


def version_of(page: str) -> str:
    """Return the fingerprint in a page's last line."""
    return page.rsplit(" ", 2)[1]


def say_pick(feature: Feature) -> str:
    """Say which size the goblin would build, and why."""
    return f"App Goblin's pick is {feature.pick}. {feature.why}"


def is_as_made(text: str) -> bool:
    """Say whether a page is still just as the script wrote it."""
    page, _, last = text.replace("\r\n", "\n").strip().rpartition("\n\n")
    return last == LAST_LINE.format("spec.json", _fingerprint(page))


def _write_facts(facts: tuple[Fact, ...]) -> Iterator[str]:
    """Yield what was read somewhere, and what nobody knows yet."""
    known = [
        f"- {_plain(fact.question)} {_plain(fact.answer)} "
        f"*(source: {_plain(fact.source)}, read {fact.read})*"
        for fact in facts
        if fact.is_known
    ]
    yield "## What was looked up"
    yield "\n".join(known) or NOTHING_READ
    if unknown := [say_unknown(fact) for fact in facts if not fact.is_known]:
        yield "## Not known yet"
        yield "\n".join(f"- {_plain(line)}" for line in unknown)


def _write_gaps(gaps: Gaps) -> Iterator[str]:
    """Yield what an attack found and nobody fixed, and which attack never ran."""
    lines = [_plain(gap) for side in gaps.values() for gap in side]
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
    origin = ORIGIN_WORDS[feature.origin].format(_plain(feature.quote))
    yield f"## {_plain(feature.name)}"
    if feature.origin != "added":
        origin += f" {feature.asks_for} is enough for that."
    yield f"{origin} Its ID is `{feature.id}`.{_say_what_it_carries(feature)}"
    yield _plain(say_pick(feature))
    yield "\n".join(
        line
        for stop, size in zip(STOPS, feature.sizes, strict=True)
        for line in _write_size(stop, size)
    )


def _say_what_it_carries(feature: Feature) -> str:
    """Name the answers and decisions behind a feature, if it has any."""
    names = ", ".join(f"`{name}`" for name in feature.carries_out)
    return f" It carries out {names}." if names else ""


def _write_size(stop: str, size: Size) -> Iterator[str]:
    """Yield the lines about one size."""
    yield f"- **{stop}, {size.issues}:** {_plain(' '.join(size.adds) or NOTHING)}"
    yield from (f"  - Done means: {_plain(line)}" for line in size.done)
    if size.risk:
        yield f"  - Risk: {_plain(size.risk)}"


def _plain(words: str) -> str:
    """Keep words from opening a comment, which would hide the rest of the page."""
    return re.sub(r"<(?=[!?/a-zA-Z])", r"\\<", words)


def _fingerprint(page: str) -> str:
    """Return a short name for exactly these words."""
    return hashlib.sha256(page.encode()).hexdigest()[:16]
