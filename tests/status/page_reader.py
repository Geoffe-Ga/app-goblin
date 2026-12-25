"""Read a page the way a person does: its words, its path and its colors."""

import re
from html.parser import HTMLParser

TOKEN = re.compile(r"--([\w-]+): light-dark\((#\w{6}), (#\w{6})\);")


class PageReader(HTMLParser):
    """Collect the words that are read out, and the looks of what's drawn."""

    def __init__(self, page: str) -> None:
        """Read the whole page."""
        super().__init__()
        self.words: list[str] = []
        self.paths: list[list[str]] = []
        self.looks: dict[str, str] = {}
        self._open: list[tuple[str, bool]] = []
        self._look = ""
        self.feed(page.partition("<body>")[2].partition("</body>")[0])

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Remember what's open, and whether it's hidden from being read out."""
        found = dict(attrs)
        self._look = found.get("class") or ""
        if self._look == "path":
            self.paths.append([])
        if tag == "i":
            self.paths[-1].append(self._look)
        self._open.append((tag, found.get("aria-hidden") == "true"))

    def handle_endtag(self, tag: str) -> None:
        """Close what was opened last. Anything else is a broken page."""
        assert self._open.pop()[0] == tag

    def handle_data(self, data: str) -> None:
        """Keep the words that aren't hidden."""
        words = " ".join(data.split())
        if words and not any(hidden for _, hidden in self._open):
            self.words.append(words)
            self.looks[words] = self._look


def read_colors(page: str) -> dict[str, dict[str, str]]:
    """Return each color by name, in light and in dark."""
    found = TOKEN.findall(page)
    return {
        "light": {name: light for name, light, _ in found},
        "dark": {name: dark for name, _, dark in found},
    }
