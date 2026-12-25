"""Name what an app is made of: sites, databases, packages and outside services."""

import json
import re
import tomllib
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from goblin.rescue.files import App, Place
from goblin.rescue.key_names import Key, find_keys
from goblin.safety.registries import REGISTRIES

ADDRESS = re.compile(r"\bhttps?://([A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,63})(?![\w.-]*@)")
# Who signs in stands before the last @, and before any question mark. With an @ after
# the question mark it can be read two ways, and one of them takes a user name for the
# host. So a host is only named when no @ comes after it.
DATABASE = re.compile(
    r"\b(postgres|mysql|mariadb|mongodb|redis|libsql|mssql)(?:ql)?(?:\+[a-z0-9]+)?s?://"
    r"(?:[^\s?\"'`]{0,300}@)?([A-Za-z0-9.-]{1,253})(?=:\d|[/?\s\"'`]|$)"
    r"(?![^\s\"'`]*@)"
)
IN_A_FILE = "the file "
DATABASE_FILE = re.compile(r".+\.(?:db|sqlite3?)")
HOSTED_DATABASE = re.compile(
    r"[\w-]+\.(?:supabase\.co|firebaseio\.com|turso\.io|convex\.cloud)"
)
HERE = frozenset({"localhost", "127.0.0.1", "db", "postgres"})
TABLE = re.compile(
    r"^\s*create\s+table\s+(?:if\s+not\s+exists\s+)?"
    r"(?:[\"`\[]?\w+[\"`\]]?\.)?[\"`\[]?(\w{1,100})"
    r"|\bcreate_table[ (]+[\"':](\w{1,100})"
    r"|\b(?:pg|mysql|sqlite)Table\(\s*[\"'`](\w{1,100})"
    r"|\b__tablename__\s*=\s*[\"'](\w{1,100})",
    re.IGNORECASE,
)
PRISMA_TABLE = re.compile(r"^model\s+(\w{1,100})\s*\{", re.MULTILINE)

# Where apps are put online. A name under one of these is somebody's app.
HOSTING = re.compile(
    r".+\.(?:azurewebsites\.net|base44\.app|bolt\.host|bubbleapps\.io|firebaseapp\.com"
    r"|fly\.dev|github\.io|herokuapp\.com|lovable\.app|netlify\.app|onrender\.com"
    r"|pages\.dev|railway\.app|repl\.co|replit\.app|replit\.dev|streamlit\.app"
    r"|vercel\.app|web\.app|webflow\.io|wixsite\.com|workers\.dev)"
)
# Addresses that code mentions and no app sends people to.
MENTIONED = re.compile(
    r"(?:.+\.)?(?:apache\.org|bitbucket\.org|creativecommons\.org|github\.com"
    r"|gitlab\.com|githubusercontent\.com|mozilla\.org|nodejs\.org|npmjs\.(?:com|org)"
    r"|opensource\.org|pypi\.org|python\.org|react\.dev|reactjs\.org|schema\.org"
    r"|sitemaps\.org|w3\.org|yarnpkg\.com|example\.(?:com|net|org))"
)
SERVICES = {
    "Airtable": r"airtable",
    "Algolia": r"algolia",
    "Amazon Web Services": r"aws|amazonaws|boto3",
    "Anthropic": r"anthropic|claude",
    "Auth0": r"auth0",
    "Clerk": r"clerk",
    "Cloudinary": r"cloudinary",
    "Firebase": r"firebase\w*",
    "GitHub": r"github_token|octokit",
    "Google": r"google\w*",
    "Mailchimp": r"mailchimp",
    "Mailgun": r"mailgun",
    "Mapbox": r"mapbox",
    "Neon": r"neon|neondatabase",
    "OpenAI": r"openai",
    "PayPal": r"paypal",
    "PlanetScale": r"planetscale|psdb",
    "PostHog": r"posthog",
    "Postmark": r"postmark",
    "Pusher": r"pusher",
    "Replicate": r"replicate",
    "Resend": r"resend",
    "SendGrid": r"sendgrid",
    "Sentry": r"sentry",
    "Shopify": r"shopify",
    "Slack": r"slack",
    "Stripe": r"stripe",
    "Supabase": r"supabase",
    "Turso": r"turso|libsql",
    "Twilio": r"twilio",
    "Upstash": r"upstash",
}
# How a key starts can name its service too.
STARTS = {
    "AIza": "Google",
    "AKIA": "Amazon Web Services",
    "ghp_": "GitHub",
    "github_pat_": "GitHub",
    "pk_live_": "Stripe",
    "pk_test_": "Stripe",
    "re_": "Resend",
    "rk_live_": "Stripe",
    "sk-ant-": "Anthropic",
    "sk-proj-": "OpenAI",
    "sk_live_": "Stripe",
    "sk_test_": "Stripe",
    "whsec_": "Stripe",
    "xox": "Slack",
}
KNOWN = {
    # A name ends where the letters do: STRIPE_KEY is Stripe, and LAWS isn't AWS.
    name: re.compile(rf"(?<![A-Za-z])(?:{words})(?![A-Za-z])", re.IGNORECASE)
    for name, words in SERVICES.items()
}

REQUIREMENTS = re.compile(r"requirements[\w.-]*\.txt")
REQUIREMENT = re.compile(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:[\[=<>!~;@#]|$)")
OTHER_LISTS = frozenset(
    {
        "Cargo.toml",
        "Gemfile",
        "Package.swift",
        "Podfile",
        "build.gradle",
        "build.gradle.kts",
        "composer.json",
        "go.mod",
        "pom.xml",
        "pubspec.yaml",
    }
)

Places = dict[str, list[Place]]


@dataclass
class Map:
    """Every part of an app that could be found, each with its places."""

    repos: list[str]
    unread: list[str]
    keys: list[Key]
    sites: Places = field(default_factory=dict)
    databases: Places = field(default_factory=dict)
    tables: Places = field(default_factory=dict)
    packages: dict[str, Places] = field(default_factory=dict)
    services: Places = field(default_factory=dict)
    addresses: Places = field(default_factory=dict)


def draw_map(app: App) -> Map:
    """Find every part of an app."""
    found = Map(repos=app.repos, unread=app.unread.copy(), keys=find_keys(app))
    hosts = _find_hosts(app)
    found.packages = _find_packages(app, found.unread)
    found.databases = _find_databases(app, hosts)
    found.tables = _find_tables(app)
    found.services = _find_services(found, hosts)
    _sort_hosts(app, hosts, found)
    return found


def _add(places: Places, name: str, place: Place) -> None:
    """Note one more place for a name."""
    places.setdefault(name, []).append(place)


def _find_hosts(app: App) -> Places:
    """Return each web address's host."""
    hosts: Places = {}
    for line in app.lines():
        for host in ADDRESS.findall(line.text):
            _add(hosts, host.lower(), line.place)
    return hosts


def _own_hosts(app: App) -> Iterator[tuple[str, Place]]:
    """Return the hosts that the app itself calls its home."""
    for path, text in app.texts.items():
        name = PurePosixPath(path).name
        if name == "CNAME":
            yield text.strip().lower(), Place(path)
        elif name == "package.json":
            home = _read(json.loads, text).get("homepage")
            if isinstance(home, str) and (address := ADDRESS.match(home)):
                yield address[1].lower(), Place(path)


def _sort_hosts(app: App, hosts: Places, found: Map) -> None:
    """Tell the app's own sites from services, and from everything else."""
    homes = []
    for host, place in _own_hosts(app):
        if ADDRESS.fullmatch(f"https://{host}") and not MENTIONED.fullmatch(host):
            hosts.setdefault(host, [place])
            homes.append(host.removeprefix("www."))
    for host, places in sorted(hosts.items()):
        if _is_own(host, homes):
            found.sites[f"https://{host}"] = places
        elif not MENTIONED.fullmatch(host) and not _services_in(host):
            found.addresses[host] = places


def _is_own(host: str, homes: list[str]) -> bool:
    """Say whether a host is one of the app's homes, under one, or on an app host."""
    under = any(f".{host}".endswith(f".{home}") for home in homes)
    return under or HOSTING.fullmatch(host) is not None


def _find_databases(app: App, hosts: Places) -> Places:
    """Return each database, by its address or its file."""
    databases: Places = {}
    for line in app.lines():
        for kind, host in DATABASE.findall(line.text):
            if host.lower() not in HERE:
                _add(databases, f"{kind} at {host.lower()}", line.place)
    for host, places in hosts.items():
        if HOSTED_DATABASE.fullmatch(host):
            databases[host] = places
    for name in app.names:
        if DATABASE_FILE.fullmatch(name):
            _add(databases, f"{IN_A_FILE}{Place(name)}", Place(name))
    return databases


def _find_tables(app: App) -> Places:
    """Return each table that the code sets up."""
    tables: Places = {}
    for line in app.lines():
        for groups in TABLE.findall(line.text):
            _add(tables, "".join(groups), line.place)
    for path, text in app.texts.items():
        if path.endswith(".prisma"):
            for name in PRISMA_TABLE.findall(text):
                _add(tables, name, Place(path))
    return tables


def _read(reader: Callable[[str], Any], text: str) -> dict[str, Any]:
    """Return what a settings file holds, or nothing if it's damaged."""
    try:
        held = reader(text)
    except (ValueError, RecursionError):
        return {}
    return held if isinstance(held, dict) else {}


def _npm_packages(text: str) -> Iterable[str]:
    """Return the packages that a package.json asks for."""
    held = _read(json.loads, text)
    for part in ("dependencies", "devDependencies", "optionalDependencies"):
        if isinstance(held.get(part), dict):
            yield from held[part]


def _toml_packages(text: str) -> Iterable[str]:
    """Return the packages that a pyproject.toml or a Pipfile asks for."""
    held = _read(tomllib.loads, text)
    listed = _inside(held, "project", "dependencies")
    if isinstance(listed, list):
        yield from _python_packages("\n".join(map(str, listed)))
    for path in (("tool", "poetry", "dependencies"), ("packages",)):
        named = _inside(held, *path)
        if isinstance(named, dict):
            yield from (name for name in named if name != "python")


def _inside(held: Any, *path: str) -> Any:
    """Return what's under a path of names, or nothing if it breaks off."""
    for name in path:
        held = held.get(name) if isinstance(held, dict) else None
    return held


def _python_packages(text: str) -> Iterable[str]:
    """Return the packages on the lines of a requirements file."""
    return (
        match[1] for line in text.splitlines() if (match := REQUIREMENT.match(line))
    )


def _find_packages(app: App, unread: list[str]) -> dict[str, Places]:
    """Return each package by its registry, and note the lists that weren't read."""
    packages: dict[str, Places] = {"npm": {}, "pypi": {}}
    for path, text in app.texts.items():
        name = PurePosixPath(path).name
        if name == "package.json":
            registry, listed = "npm", _npm_packages(text)
        elif REQUIREMENTS.fullmatch(name):
            registry, listed = "pypi", _python_packages(text)
        elif name in {"pyproject.toml", "Pipfile"}:
            registry, listed = "pypi", _toml_packages(text)
        else:
            if name in OTHER_LISTS:
                unread.append(f"The packages that {Place(path)} lists")
            continue
        for package in listed:
            if REGISTRIES[registry].names.fullmatch(package):
                _add(packages[registry], package, Place(path))
    return packages


def _services_in(words: str) -> list[str]:
    """Name each service that a name or a host points to."""
    apart = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", words)
    return [name for name, pattern in KNOWN.items() if pattern.search(apart)]


def _find_services(found: Map, hosts: Places) -> Places:
    """Return each outside service, with the places that gave it away."""
    clues = [(service, key.place) for key in found.keys for service in _behind(key)]
    for places in (*found.packages.values(), hosts):
        for words in places:
            clues += [(name, places[words][0]) for name in _services_in(words)]
    services: Places = {}
    for service, place in clues:
        if place not in services.get(service, []):
            _add(services, service, place)
    return dict(sorted(services.items()))


def _behind(key: Key) -> set[str]:
    """Name the services that a key's name or its first letters point to."""
    starts = (name for start, name in STARTS.items() if key.value.startswith(start))
    return {*_services_in(key.name), *starts}
