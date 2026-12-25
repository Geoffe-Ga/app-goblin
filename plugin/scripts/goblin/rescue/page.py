"""Write the map of an app on one page, in plain words and with no key on it."""

from collections.abc import Iterable, Iterator

from goblin.rescue.files import Place
from goblin.rescue.parts import Map, Places
from goblin.safety.quote import show_hidden

# Enough to look something up. A key used in forty files doesn't need forty.
SHOWN = 3
REGISTRY_NAMES = {"npm": "JavaScript", "pypi": "Python"}
OPENING = """# What this app is made of

This comes from reading the code. Nothing in the app was changed, and nothing was
tried on a live site. Keys are listed by name and place, never with their value.

It doesn't say which keys or tables are exposed. That takes a check of its own."""


def write_page(found: Map) -> str:
    """Return the whole map as Markdown."""
    parts = [
        OPENING,
        _part(
            "Repos", _bullets(found.repos), "No repo. This folder isn't tied to one."
        ),
        _part("Live sites", _placed(found.sites), "No address of its own in the code."),
        _part("Databases", _databases(found), "None in the code."),
        _part("Keys", _placed(_by_name(found)), "No key in the code or its history."),
        _part("Packages", _packages(found.packages), "No list of packages."),
        _part("Outside services", _placed(found.services), "None in the code."),
    ]
    if found.addresses:
        lines = ["Ask whose these are.", "", *_placed(found.addresses)]
        parts.append(_part("Other addresses in the code", lines, ""))
    parts.append(
        _part("Not looked at", _bullets(found.unread), "Nothing was left out.")
    )
    return "\n\n".join(parts) + "\n"


def _part(title: str, lines: Iterable[str], nothing: str) -> str:
    """Write one part, and say so when nothing was found."""
    return f"## {title}\n\n" + ("\n".join(lines) or nothing)


def _bullets(lines: Iterable[str]) -> Iterator[str]:
    """Write each line as one of a list."""
    return (f"- {show_hidden(line)}" for line in lines)


def _placed(places: Places) -> Iterator[str]:
    """Write each name with where it was found."""
    return _bullets(f"{name}: {_where(found)}" for name, found in places.items())


def _where(places: list[Place]) -> str:
    """Name the first few places, and count the rest."""
    shown = "; ".join(map(str, places[:SHOWN]))
    left = len(places) - SHOWN
    return f"{shown}; and {left} more" if left > 0 else shown


def _by_name(found: Map) -> Places:
    """Gather the places of each key, and drop the values."""
    keys: Places = {}
    for key in found.keys:
        places = keys.setdefault(key.name, [])
        if key.place not in places:
            places.append(key.place)
    return dict(sorted(keys.items()))


def _databases(found: Map) -> Iterator[str]:
    """Write each database, then the tables that the code sets up."""
    yield from _placed(found.databases)
    if found.tables:
        yield "\nTables that the code sets up:\n"
        yield from _placed(dict(sorted(found.tables.items())))


def _packages(packages: dict[str, Places]) -> Iterator[str]:
    """Write the packages of each language on one line."""
    for registry, places in packages.items():
        if places:
            yield f"- {REGISTRY_NAMES[registry]}: {', '.join(sorted(places))}"
