"""Turn GitHub's own warnings about packages into issues, without asking an AI.

Dependabot compares the packages an app uses with the published security warnings.
That's exact and costs nothing, so the scan only has to pass it on.
"""

import hashlib
import re
from http import HTTPStatus
from typing import Any

from goblin.github.client import Client, GitHubError, HelperError
from goblin.safety.quote import show_hidden
from goblin.scans.filing import Draft, Run
from goblin.scans.finding import quoted, short_title

NEXT_PAGE = re.compile(r'<([^>]+)>; rel="next"')
OFF = (
    "GitHub won't show this repo's warnings about packages. Turn on Dependabot alerts "
    "in the repo's settings, under Advanced Security. If they're on, check that the "
    "workflow still has vulnerability-alerts: read."
)
NO_FIX = (
    "There's no version that fixes it yet. Ask for another package or a way around."
)
BODY = """\
`{manifest}` asks for `{package}`, and there's a published security warning about it. \
Versions `{affected}` have the problem.

**What the warning says**

{summary}

**A way to fix it**

{fix}

---

This comes from [GitHub's own warning]({address}), which calls it {severity}, and not \
from Claude."""


class WarningsOffError(HelperError):
    """Nobody looked for warnings, which isn't the same as finding none."""


def read_warnings(client: Client, repo: str) -> list[Any]:
    """Return every open warning about a package this app uses.

    Raises:
        WarningsOffError: GitHub isn't looking for them in this repo.
        GitHubError: GitHub failed in another way.
    """
    path = f"/repos/{repo}/dependabot/alerts?state=open&per_page=100"
    found: list[Any] = []
    # This list has no page numbers. Each answer names the address of the next.
    while path:
        try:
            reply = client.send("GET", path)
        except GitHubError as error:
            is_off = error.status in {HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND}
            if is_off and not error.rate_limited:
                raise WarningsOffError(OFF) from error
            raise
        found += reply.json()
        path = _next_page(client, reply.headers.get("Link", ""))
    return found


def _next_page(client: Client, links: str) -> str:
    """Return the path of the next part, or nothing after the last one."""
    following = NEXT_PAGE.search(links)
    if not following:
        return ""
    address = following[1]
    # The key goes along with the question, so it's only asked where the first was.
    if not address.startswith(f"{client.api}/"):
        raise GitHubError(HTTPStatus.OK, "the next page is on another server")
    return address.removeprefix(client.api)


def _plain(text: str) -> str:
    """Write a name from outside so that it stays one piece of plain code."""
    return show_hidden(" ".join(text.split())).replace("`", "'")


def draft_warning(run: Run, warning: Any) -> Draft:
    """Write the issue for one warning."""
    dependency, flaw = warning["dependency"], warning["security_vulnerability"]
    package = _plain(dependency["package"]["name"])
    manifest = _plain(dependency["manifest_path"])
    known_as = warning["security_advisory"]["ghsa_id"]
    fixed = _plain((flaw["first_patched_version"] or {}).get("identifier") or "")
    place = f"{manifest}\n{package}\n{known_as}"
    fix = f"Update `{package}` to `{fixed}` or later, and change nothing else."
    title = f"Update {package} to {fixed}" if fixed else f"{package} has a warning"
    return Draft(
        fingerprint=hashlib.sha256(place.encode()).hexdigest()[:16],
        severity=flaw["severity"],
        title=short_title(title),
        body=BODY.format(
            manifest=manifest,
            package=package,
            affected=_plain(flaw["vulnerable_version_range"]),
            summary=quoted(warning["security_advisory"]["summary"]),
            fix=fix if fixed else NO_FIX,
            address=f"{run.home}/security/dependabot/{int(warning['number'])}",
            severity=flaw["severity"],
        ),
        file=manifest,
        line=1,
    )
