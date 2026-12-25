"""Write the page that the setup yes covers, and read the choices back from it.

What gets built comes from this page and from nowhere else, so nobody can agree to
one repo and get another.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from goblin.state.look import PLANNING_FOLDER

PAGE = "SETUP.md"
LANGUAGES = {
    "python": "Python",
    "typescript": "TypeScript",
    "go": "Go",
    "rust": "Rust",
    "java": "Java",
    "csharp": "C#",
    "ruby": "Ruby",
    "swift": "Swift",
    "kotlin": "Kotlin",
    "cpp": "C++",
}
# The generator gives a folder to these two. The others stand at the top.
IN_FOLDERS = frozenset({"python", "typescript"})
READERS = {
    "private": "Only you and the people you invite",
    "public": "Anyone, with every earlier version of it",
}
LICENSES = {
    "none": "None yet, so nobody else may use it",
    "mit": "MIT, held by {holder}",
    "apache-2.0": "Apache 2.0",
}
FOLDER = re.compile(r"[a-z][a-z0-9_-]{0,39}", re.ASCII)
HOLDER = re.compile(r"[^\x00-\x1f\x7f|<>`]{1,100}")
ROW = re.compile(r"^\| (?P<what>[A-Z][a-z ]+) \| (?P<choice>.+) \|$", re.MULTILINE)
PLACE = re.compile(r"(?P<language>\S+) in `(?P<folder>[^`]+)/`")

BY_HAND = (
    f"{PAGE} isn't as the script wrote it, so it can't tell what they said yes to. "
    "Write it again with repo_setup.py choose, show it and ask again."
)
NOT_LISTED = "Choose who can read it and the license from the list."
NO_HOLDER = "MIT needs the name of who holds it, and only MIT does."
ODD_HOLDER = "Write the holder's name on one line, without marks."
ODD_PARTS = (
    "Give one language alone, or Python and TypeScript with a folder each, like "
    "python:backend,typescript:frontend."
)
TWICE = "Name each language and each folder once."
LOCK = {
    "public": (
        "The main branch gets a lock. From then on, a change gets in through a pull "
        "request that passed its checks and Claude's review."
    ),
    "private": (
        "On GitHub's free plan, a private repo can't lock its main branch. Claude "
        "still waits for every check and review, but GitHub won't stop anyone who "
        "doesn't. A paid GitHub plan adds the lock."
    ),
}
ONCE = (
    "No review looks at them, because the reviewer isn't there yet. That happens this "
    "once."
)
MERGE = "You read what it says and press **Merge**."
TEXT = """\
# Setting up {name}

One yes covers everything on this page.

| What | Choice |
|---|---|
| Repo | {repo} |
| Who can read it | {readers} |
| Starter | {starter} |
| License | {license} |

## What happens after your yes

1. Claude makes the repo, if there isn't one.
2. The starter app and its checks go straight onto the main branch. {once}
3. Your plan and Claude's reviewer come in the first pull request. {merge}
4. You connect the reviewer, with a token that only you handle.
5. {lock}

Nothing here is bought, and no file you already have in the repo is replaced.
"""


class SetupError(Exception):
    """Nothing was set up, and the message says why."""


@dataclass(frozen=True)
class Choices:
    """What the person chose for the repo.

    Attributes:
        repo: The repo as owner/name.
        readers: "private" or "public".
        parts: Each language, and its folder. An empty folder means the top.
        license: "none", "mit" or "apache-2.0".
        holder: Who holds the copyright, which only MIT asks for.
    """

    repo: str
    readers: str
    parts: tuple[tuple[str, str], ...]
    license: str = "none"
    holder: str = ""

    def __post_init__(self) -> None:
        """Refuse choices that the starter can't be made from.

        Raises:
            SetupError: One of them can't be used.
        """
        if self.readers not in READERS or self.license not in LICENSES:
            raise SetupError(NOT_LISTED)
        if (self.license == "mit") != bool(self.holder):
            raise SetupError(NO_HOLDER)
        if self.holder and not HOLDER.fullmatch(self.holder):
            raise SetupError(ODD_HOLDER)
        _check_parts(self.parts)

    @property
    def name(self) -> str:
        """The app's name, which is the repo's."""
        return self.repo.partition("/")[2]


def _check_parts(parts: tuple[tuple[str, str], ...]) -> None:
    """Refuse languages or folders that the generator doesn't know."""
    languages = [language for language, _ in parts]
    folders = [folder for _, folder in parts]
    if not parts or not set(languages) <= set(LANGUAGES):
        raise SetupError(f"Choose from these languages: {', '.join(LANGUAGES)}.")
    if parts == ((languages[0], ""),):
        return
    if not all(map(FOLDER.fullmatch, folders)) or not set(languages) <= IN_FOLDERS:
        raise SetupError(ODD_PARTS)
    if len(set(languages)) < len(parts) or len(set(folders)) < len(parts):
        raise SetupError(TWICE)


def read_parts(text: str) -> tuple[tuple[str, str], ...]:
    """Read languages the way the generator takes them, like python:backend."""
    pairs = (part.strip().partition(":") for part in text.split(","))
    return tuple((language, folder) for language, _, folder in pairs)


def write_page(choices: Choices) -> str:
    """Return the page that shows the choices, and what a yes to them allows."""
    starter = ", ".join(
        f"{LANGUAGES[language]} in `{folder}/`" if folder else LANGUAGES[language]
        for language, folder in choices.parts
    )
    return TEXT.format(
        name=choices.name,
        repo=choices.repo,
        readers=READERS[choices.readers],
        starter=starter,
        license=LICENSES[choices.license].format(holder=choices.holder),
        lock=LOCK[choices.readers],
        once=ONCE,
        merge=MERGE,
    )


def save_page(app: Path, choices: Choices) -> Path:
    """Write the page into the app's planning files.

    Raises:
        SetupError: The app has no planning files.
        OSError: The page can't be written.
    """
    folder = app / PLANNING_FOLDER
    if not folder.is_dir():
        raise SetupError(f"There's no {PLANNING_FOLDER} in {app}.")
    page = folder / PAGE
    page.write_text(write_page(choices), encoding="utf-8")
    return page


def read_page(app: Path) -> Choices:
    """Return the choices on the page.

    Raises:
        SetupError: There's no page, or somebody changed it by hand.
        OSError: The page can't be read.
    """
    page = app / PLANNING_FOLDER / PAGE
    if not page.is_file():
        raise SetupError(f"There's no {PAGE} yet. Write it with repo_setup.py choose.")
    text = page.read_text(encoding="utf-8")
    try:
        choices = _read(dict(ROW.findall(text)))
    except (KeyError, StopIteration, SetupError) as error:
        raise SetupError(BY_HAND) from error
    # The rest of the page says what the yes allows, so it counts as well.
    if write_page(choices) != text:
        raise SetupError(BY_HAND)
    return choices


def _read(rows: dict[str, str]) -> Choices:
    """Turn the words on the page back into choices."""
    known = {shown: language for language, shown in LANGUAGES.items()}
    starter = rows["Starter"]
    placed = PLACE.findall(starter) or [(starter, "")]
    chosen, holder = _read_license(rows["License"])
    return Choices(
        repo=rows["Repo"],
        readers=next(k for k, v in READERS.items() if v == rows["Who can read it"]),
        parts=tuple((known[shown], folder) for shown, folder in placed),
        license=chosen,
        holder=holder,
    )


def _read_license(shown: str) -> tuple[str, str]:
    """Return the license, and the name that MIT carries."""
    before = LICENSES["mit"].partition("{")[0]
    if shown.startswith(before):
        return "mit", shown.removeprefix(before)
    return next(key for key, words in LICENSES.items() if words == shown), ""
