"""Find what a person should see before it merges: rules 5 and 6.

The words are a wide net on purpose. A harmless change that waits costs a
minute, and a risky one that slips through can't always be undone.
"""

import re
from collections.abc import Iterable
from typing import NamedTuple

from goblin.approvals.report_yes import agreed_in_reports
from goblin.approvals.risks import Closing, agreed_kinds, closes_planned
from goblin.approvals.source import ApprovalError
from goblin.gate.behavior import changed_behavior
from goblin.gate.change import MEDIA, ChangedFile, read_change
from goblin.gate.check_settings import changed_settings
from goblin.gate.parts import NO, YES, Answer, PullRequest
from goblin.gate.rules import closed_issues
from goblin.github.client import Client
from goblin.github.issues import list_issues

# Rule 6. These decide what may merge, so no yes for an epic covers them.
GUARDED = re.compile(
    # GitHub also reads who has to approve from these two places.
    r"\.github/.*|(?:docs/)?codeowners"
    r"|(?:.*/)?(?:claude|claude\.local|agents)\.md"
    r"|(?:.*/)?\.claude/.*|(?:.*/)?\.mcp\.json"
    # The plan the person agreed to, with their approvals.
    r"|docs/goblin/.*"
    # The review and the gate, in an app and in App Goblin itself.
    r"|scripts/review/.*"
    r"|plugin/templates/review/.*|plugin/scripts/(?:merge_gate|install_review)\.py"
    r"|plugin/scripts/goblin/(?:gate|review|github|approvals)/.*"
    # What the workflows run, and how strict it is.
    r"|scripts/(?:check-all|lint|format|typecheck|security|complexity|test"
    r"|coverage|mutation)\.sh"
    r"|(?:.*/)?\.(?:pre-commit-config\.ya?ml|secrets\.baseline|coveragerc"
    r"|pip-audit-known-vulnerabilities|bandit|pylintrc|eslintrc.*|eslintignore)"
    r"|(?:.*/)?(?:ruff|mypy|pytest|tox)\.(?:toml|ini)|(?:.*/)?setup\.cfg"
    r"|(?:.*/)?(?:eslint|jest|vitest|playwright)\.config\.\w+"
    r"|(?:.*/)?tsconfig(?:\..*)?\.json",
    re.DOTALL,
)

PACKAGES = "new packages"
# A manifest or a lockfile. Its name alone is enough, because a new package can
# look like any other line in it.
PACKAGE_FILES = re.compile(
    r"requirements.*\.(?:txt|in)|constraints.*\.txt|pyproject\.toml|setup\.py"
    r"|pipfile(?:\.lock)?|(?:poetry|uv|pdm)\.lock|environment\.ya?ml"
    r"|package(?:-lock)?\.json|npm-shrinkwrap\.json|yarn\.lock|\.yarnrc\.yml|\.npmrc"
    r"|pnpm-(?:lock|workspace)\.ya?ml|bun\.lockb?|deno\.(?:jsonc?|lock)"
    r"|go\.(?:mod|sum)|cargo\.(?:toml|lock)|gemfile(?:\.lock)?|.*\.gemspec"
    r"|composer\.(?:json|lock)|package\.(?:swift|resolved)|podfile(?:\.lock)?"
    r"|(?:build|settings)\.gradle(?:\.kts)?|libs\.versions\.toml|pom\.xml"
    r"|\.gitmodules|(?:.*\.)?(?:dockerfile|containerfile)(?:\..*)?"
    r"|(?:docker-)?compose.*\.ya?ml",
    re.DOTALL,
)
# The same, in the middle of ordinary code.
FETCHED_CODE = re.compile(
    r"^[+-]Subproject commit |<script\b[^>]{0,300}\ssrc=[\"']?(?:https?:)?//"
    r"|\b(?:from|import|require)\s*\(?\s*[\"']https?://"
    r"|\b(?:pip3?|npm|pnpm|yarn|bun|uv|gem|cargo|apt|apt-get|brew)\s+(?:i|install|add)\b"
    r"|\b(?:npx|uvx|pipx)\s|\b(?:curl|wget)\b[^|\n]{0,300}\|\s*\w*sh\b",
    re.MULTILINE | re.IGNORECASE,
)

# Words as `plain_words` leaves them: lowercase, with one space between two.
WORDS = {
    "sign-in": (
        r"auth|authn|authenticat\w*|oauth2?|openid|oidc|saml|sso|jwts?|cookies?"
        r"|(?:log|sign) ?(?:in|out|up|on)s?|sessions?|passwords?|passwd|passcodes?"
        r"|passkeys?|webauthn|t?otp|mfa|2fa|bcrypt|argon2|scrypt|clerk"
    ),
    "permissions": (
        r"authz|(?:un)?authori[sz]\w*|permissions?|permitted|privileges?|roles"
        r"|(?:user|account|member|current|required?|has|is|set|change|update|new)"
        r" role|role id|is owner|admins?|superusers?|acls?|rbac|rls|cors|csrf"
        r"|access control\w*|(?:create|alter|security) policy|grant|revoke|chmod|sudo"
    ),
    "payments": (
        r"pay|pays|paying|paid|payments?|payouts?|paypal|stripe|checkouts?|billing"
        r"|invoic\w+|pric(?:e|es|ing)|subscriptions?|refund\w*|charg(?:e|es|ed|ing)"
        r"|(?:credit|debit) cards?|card numbers?|purchas\w+|donat\w+|coupons?|iban"
    ),
    "personal data": (
        r"e ?mails?|(?:tele)?phones?|(?:home|street|postal|billing|shipping|ip)"
        r" address\w*|(?:post|postal|zip) ?codes?|birth\w*|dob|ssn|social security"
        r"|passports?|(?:first|last|full|sur|middle) ?names?|genders?|ethnicity"
        r"|religions?|medical|health records?|patients?|diagnos(?:is|es)|gdpr"
        r"|personal|geo ?location|latitudes?|longitudes?|profiles?|customers?"
    ),
    "deleting data": (
        r"delet\w+|destroy\w*|purg\w+|eras(?:e|es|ed|ing)|wip(?:e|es|ed|ing)|rmtree"
        r"|unlink|rm|truncate (?:table|cascade)|remove all|os remove|fs remove"
        r"|drop (?:table|column|database|schema|index|view|collection|constraint"
        r"|all|if exists|type|role|user)"
    ),
    "database changes": (
        r"migrat\w+|(?:create|alter|rename) (?:unique )?(?:table|index|view|type"
        r"|trigger|function|schema|database|sequence|extension|column|all|collection)"
        r"|(?:add|drop|alter|rename|mapped) (?:column|constraint|table|index)"
        r"|(?:primary|foreign) keys?|insert into|(?:pg|mysql|sqlite) table"
    ),
    "secrets": (
        r"secrets?|credentials?|tokens?|(?:api|access|private|signing|encryption"
        r"|service|master) ?keys?|encrypt\w*|decrypt\w*|environ|getenv|process env"
        r"|import meta env|dotenv"
    ),
}
RISKY_WORDS = {kind: re.compile(rf"\b(?:{words})\b") for kind, words in WORDS.items()}
# SQL is told from plain words by its capitals.
RISKY_SQL = {
    "deleting data": re.compile(r"\b(?:DROP|DELETE|TRUNCATE)\b"),
    "database changes": re.compile(r"\b(?:CREATE|ALTER)\b|\bUPDATE\b.{0,300}\bSET\b"),
}
RISKY_NAMES = {
    "database changes": re.compile(
        r"(?:.*/)?(?:migrations?|alembic|prisma|drizzle|supabase)/.*|.*\.(?:sql|prisma)"
        r"|(?:.*/)?(?:models?|schemas?)(?:\.\w+|/.*)",
        re.DOTALL,
    ),
    "secrets": re.compile(
        r"(?:.*/)?\.env.*|.*\.(?:pem|key|p12|pfx|keystore|jks)", re.DOTALL
    ),
}

# Words in these can't do anything to a person's app.
HARMLESS = re.compile(
    rf"{MEDIA.pattern}|"
    r".*\.(?:md|rst|css|scss|less)|(?:license|changelog|readme)(?:\.txt)?"
    r"|(?:.*/)?(?:tests?|__tests__|__snapshots__)/.*"
    r"|(?:.*/)?(?:test_[^/]*|[^/]*_test|conftest)\.\w+"
    r"|(?:.*/)?[^/]*\.(?:test|spec)\.\w+",
    re.DOTALL,
)
CAPITALS = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
NOT_A_WORD = re.compile(r"[\W_]+")

UNCLEAR = "a change GitHub doesn't show"
NAME_LENGTH = 120
CLEAR_OF_RISK = "Nothing in it looks risky."
CLEAR_OF_RULES = "It touches none of them."
AGREED = "The person said yes to this: {}."
NOT_LISTED = "Their yes to the epic doesn't cover that in this issue."
NOT_IN_REPORT = 'Their "Build it now" doesn\'t cover that.'
ONE_OF_TWO = (
    " It also closes an issue from the plan, and that one has a yes of its own. Close "
    "one of the two here, and the other in a pull request of its own."
)
WAITS = "This waits for the person. It touches "


class Risk(NamedTuple):
    """One kind of risky change, and the file it's in."""

    kind: str
    name: str


def find_risks(files: Iterable[ChangedFile]) -> list[Risk]:
    """Return each kind of risky change in each file."""
    return [
        Risk(kind, file.names[0]) for file in files for kind in sorted(_kinds(file))
    ]


def no_risky_change(client: Client, pull: PullRequest) -> Answer:
    """Rule 5: nothing risky merges unless the person said yes to it.

    Their yes covers the changes on the epic's list, each in its own issue. A report
    names its own, and "Build it now" is the yes to those. One change can't go by both,
    because each yes is another message.
    """
    risks = find_risks(read_change(client, pull))
    if not risks:
        return Answer(YES, CLEAR_OF_RISK)
    here = pull.repo.lower()
    numbers = [number for number, repo in closed_issues(pull) if repo == here]
    agreed: frozenset[str] = frozenset()
    why = NOT_LISTED
    try:
        # Without a message there's no yes, so there's nothing to look for.
        filed = list_issues(client, pull.repo) if pull.message else []
        closing = Closing(numbers, filed)
        in_reports = agreed_in_reports(client, pull.repo, closing, pull.message)
        if in_reports is None:
            agreed = agreed_kinds(client, pull.repo, closing, pull.message)
        else:
            agreed, why = in_reports, _say_not_reported(closing)
    except ApprovalError as error:
        why = str(error)
    if waiting := [risk for risk in risks if risk.kind not in agreed]:
        return Answer(NO, f"{WAITS}{_sum_up(waiting)}. {why}")
    return Answer(YES, AGREED.format(_sum_up(risks)))


def _say_not_reported(closing: Closing) -> str:
    """Say what "Build it now" doesn't cover, and what to do when that's in the plan."""
    return f"{NOT_IN_REPORT}{ONE_OF_TWO if closes_planned(closing) else ''}"


def leaves_the_gate_alone(client: Client, pull: PullRequest) -> Answer:
    """Rule 6: the rules, the workflows and the gate change only by hand.

    So do the tests of what a rescued app does today.
    """
    files = read_change(client, pull)
    guarded = [
        name for file in files for name in file.names if GUARDED.fullmatch(name.lower())
    ]
    # These list the packages too, so what changed inside decides.
    guarded += changed_settings(client, pull, files)
    # Visits may be added to these, and none may change.
    guarded += changed_behavior(client, pull, files)
    if guarded:
        return Answer(NO, f"{WAITS}{_list(guarded)}.")
    return Answer(YES, CLEAR_OF_RULES)


def plain_words(text: str) -> str:
    """Split names like `deleteUser` and `delete_user` into plain words."""
    return NOT_A_WORD.sub(" ", CAPITALS.sub(" ", text)).lower()


def _kinds(file: ChangedFile) -> set[str]:
    """Return the kinds of risk in one file."""
    names = [name.lower() for name in file.names]
    harmless = [bool(HARMLESS.fullmatch(name)) for name in names]
    found = _kinds_by_name(names)
    # A move doesn't show what's inside, so a test can't become part of the app.
    if not file.is_clear or (harmless[-1] and not harmless[0]):
        found.add(UNCLEAR)
    return found if all(harmless) else found | _kinds_in_text(file)


def _kinds_by_name(names: list[str]) -> set[str]:
    """Return the kinds of risk that a file has whatever is in it."""
    kinds = {
        kind for kind, risky in RISKY_NAMES.items() if any(map(risky.fullmatch, names))
    }
    is_package = any(PACKAGE_FILES.fullmatch(name.split("/")[-1]) for name in names)
    return kinds | ({PACKAGES} if is_package else set())


def _kinds_in_text(file: ChangedFile) -> set[str]:
    """Return the kinds of risk that the names and the changed lines speak of.

    A line that goes away counts too, because it may be the one that checked.
    So does the function GitHub names above each group of lines.
    """
    lines = [
        line.split("@@", 2)[-1] if line.startswith("@@") else line
        for line in file.patch.split("\n")
        if line.startswith(("+", "-", "@@"))
    ]
    text = "\n".join(lines)
    words = plain_words("\n".join([*file.names, text]))
    found = {kind for kind, risky in RISKY_WORDS.items() if risky.search(words)}
    found |= {kind for kind, risky in RISKY_SQL.items() if risky.search(text)}
    if FETCHED_CODE.search(text):
        found.add(PACKAGES)
    return found


def _sum_up(risks: list[Risk]) -> str:
    """Name each kind of risk once, and where it is."""
    by_kind: dict[str, list[str]] = {}
    for risk in risks:
        by_kind.setdefault(risk.kind, []).append(risk.name)
    return "; ".join(f"{kind} in {_list(names)}" for kind, names in by_kind.items())


def _list(names: list[str]) -> str:
    """Name the first file, and count the rest."""
    more = len(names) - 1
    return names[0][:NAME_LENGTH] + (f" and {more} more" if more else "")
