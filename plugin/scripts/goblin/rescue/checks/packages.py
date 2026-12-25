"""Check the packages that a half-built app already uses.

Each one has to exist, be the one that was meant, have no published security hole
in the version that's installed, and say what its license is. Only the names and
versions of packages leave this computer, for the registry they come from.
"""

import re
from collections.abc import Iterable, Mapping
from typing import Any

from goblin.rescue.checks.registry_pages import Hole, License, find_npm_holes, read_page
from goblin.rescue.checks.result import Leak, Result, name_places
from goblin.rescue.checks.versions import Versions, read_npm, read_pypi, tidy
from goblin.rescue.files import App, Place
from goblin.rescue.parts import Places
from goblin.safety.packages import looks_like
from goblin.safety.registries import NPM, PYPI, REGISTRIES, SILENT, Fetch, NoAnswerError

MADE_UP = "made-up package"
HOLE = "published hole"

RATINGS = ("low", "moderate", "high", "critical")
NAMED = 5


def check_packages(app: App, packages: Mapping[str, Places], fetch: Fetch) -> Result:
    """Ask the registries about every package that the app asks for.

    Args:
        app: What was read of the app.
        packages: The packages on the app's map, by registry.
        fetch: Asks one address, as goblin.safety.registries.fetch_json does.
    """
    result = Result()
    fetch = _give_up_when_silent(fetch)
    for registry, versions in (("npm", read_npm(app)), ("pypi", read_pypi(app))):
        places: Places = {}
        for name, found in packages.get(registry, {}).items():
            places.setdefault(versions.aliases.get(name, name), []).extend(found)
        lookup = Lookup(registry, versions, fetch, result)
        good = sum(lookup.check(name, places[name]) for name in sorted(places))
        if good:
            result.fine.append(
                f"{good} of {len(places)} packages from {lookup.label} exist, aren't "
                "look-alikes and say what their license is."
            )
        lookup.name_gaps(places)
        if registry == "npm":
            lookup.check_npm_holes()
    return result


class Lookup:
    """Looks up the packages of one registry, and notes what's wrong with them."""

    def __init__(
        self, registry: str, versions: Versions, fetch: Fetch, result: Result
    ) -> None:
        """Remember what to ask, and where to note the answers."""
        self.label = REGISTRIES[registry].label
        self._registry = registry
        self._versions = versions
        self._fetch = fetch
        self._result = result
        self._unanswered: dict[str, list[str]] = {}

    def check(self, name: str, places: list[Place]) -> bool:
        """Look one package up, and say whether nothing is wrong with it."""
        if self._key(name) in self._versions.elsewhere:
            self._ask(f"{name} isn't from {self.label}, so it wasn't looked up.")
            return False
        if name in self._versions.mirrored:
            return False
        version = next(iter(self._versions.installed.get(self._key(name), {})), "")
        try:
            page = read_page(self._registry, name, version, self._fetch)
        except NoAnswerError as error:
            self._unanswered.setdefault(str(error), []).append(name)
            return False
        problems = list(self._look_alike(name))
        if page is None:
            self._result.unsure += problems
            self._note_missing(name, places)
            return False
        if not page.has_version:
            problems.append(f"{self.label} has no version {version} of {name}.")
        if page.license is License.IN_A_FILE:
            problems.append(f"{name} keeps its license in a file. Read it before use.")
        elif page.license is License.MISSING:
            problems.append(
                f"{name} doesn't say what its license is, so nobody was given leave to "
                "use it. Ask its authors, or use another."
            )
        self._result.unsure += problems
        self._note_holes(name, version, page.holes, name_places(places))
        return not problems

    def name_gaps(self, names: Iterable[str]) -> None:
        """Say which packages weren't checked, or not for published holes."""
        for reason, missed in self._unanswered.items():
            self._ask(f"{self.label} couldn't be asked about {_few(missed)}: {reason}.")
        if mirrored := sorted(self._versions.mirrored.intersection(names)):
            self._ask(
                f"This app installs through a mirror of {self.label}. Nobody looked up "
                f"{_few(mirrored)}, because the mirror's packages can be different."
            )
        known = {*self._versions.installed, *self._versions.elsewhere, *mirrored}
        tools = self._versions.tools
        gaps = [n for n in sorted(names) if self._key(n) not in known | tools]
        if gaps:
            self._ask(
                f"No exact version is written down for {_few(gaps)}, so no published "
                "hole was looked for."
            )
        if tools:
            self._ask(
                f"{self.label} packages that only run while the app is being built "
                "weren't checked for published holes."
            )

    def check_npm_holes(self) -> None:
        """Look for published holes in everything that npm installs."""
        left = {
            name: list(each.items()) for name, each in self._versions.installed.items()
        }
        # npm doesn't say which version a warning is about, so each round asks
        # about one version of each package.
        while left:
            asked = {name: versions.pop(0) for name, versions in left.items()}
            left = {name: versions for name, versions in left.items() if versions}
            try:
                holes = find_npm_holes(
                    {name: version for name, (version, _) in asked.items()}, self._fetch
                )
            except NoAnswerError as error:
                self._ask(f"npm couldn't be asked about published holes: {error}.")
                return
            for name in sorted(holes):
                version, place = asked[name]
                self._note_holes(name, version, holes[name], str(place))

    def _key(self, name: str) -> str:
        """Return a name the way the versions are kept under."""
        return tidy(name) if self._registry == "pypi" else name

    def _ask(self, words: str) -> None:
        """Note something that only a person can settle."""
        self._result.unsure.append(words)

    def _look_alike(self, name: str) -> Iterable[str]:
        """Say so when a name could be mistaken for a well-known one."""
        if famous := looks_like(self._registry, name):
            yield (
                f"{name} is one slip away from {famous}, which is well known. Ask "
                "which one was meant."
            )

    def _note_missing(self, name: str, places: list[Place]) -> None:
        """Note a package that the registry doesn't have."""
        if name.startswith("@"):
            self._ask(
                f"{self.label} shows no package called {name}. It's private, or its "
                "name is made up. Ask which."
            )
            return
        what = (
            f"{self.label} has no package called {name}. Anyone could take that name "
            "and put their own code into the app."
        )
        self._result.leaks.append(Leak(MADE_UP, what, name_places(places)))

    def _note_holes(
        self, name: str, version: str, holes: tuple[Hole, ...], where: str
    ) -> None:
        """Note the published holes in one version, and what closes them."""
        if not holes:
            return
        count = (
            "a published hole" if len(holes) == 1 else f"{len(holes)} published holes"
        )
        rated = [RATINGS.index(hole.rating) for hole in holes if hole.rating in RATINGS]
        worst = f", rated up to {RATINGS[max(rated)]}" if rated else ""
        what = f"{name} {version} has {count}{worst}. {self._cure(version, holes)}"
        self._result.leaks.append(Leak(HOLE, what, where))

    def _cure(self, version: str, holes: tuple[Hole, ...]) -> str:
        """Name the first version that closes every hole, if there is one."""
        shape = REGISTRIES[self._registry].versions
        cures = [
            min(
                (
                    each
                    for each in hole.closed_in
                    if shape.fullmatch(each) and _numbers(each) > _numbers(version)
                ),
                key=_numbers,
                default="",
            )
            for hole in holes
        ]
        if not all(cures):
            return "Not every one has a fixed version yet."
        return f"Version {max(cures, key=_numbers)} closes what's known."


def _give_up_when_silent(fetch: Fetch) -> Fetch:
    """Stop asking a registry that doesn't answer, so nobody waits for each package."""
    silent: set[str] = set()

    def ask(url: str, body: object = None) -> Any:
        """Ask, unless this registry was silent before."""
        registry = NPM if url.startswith(NPM) else PYPI
        if registry in silent:
            raise NoAnswerError(SILENT)
        try:
            return fetch(url, body)
        except NoAnswerError as error:
            if str(error) == SILENT:
                silent.add(registry)
            raise

    return ask


def _few(names: list[str]) -> str:
    """Name the first few, and count the rest."""
    more = f" and {len(names) - NAMED} more" if len(names) > NAMED else ""
    return f"{', '.join(names[:NAMED])}{more}"


def _numbers(version: str) -> tuple[int, ...]:
    """Return a version as numbers that can be compared."""
    return tuple(map(int, re.findall(r"\d+", version)))
