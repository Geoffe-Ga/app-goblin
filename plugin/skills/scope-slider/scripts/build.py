#!/usr/bin/env python3
"""Build an interactive scope-slider page from a JSON sheet.

Usage:
    python3 build.py SHEET.json [--out PAGE.html]

Validates the sheet (see ../references/schema.md), refuses one that carries a
credential, checks theme tokens against a strict allowlist so DESIGN.md-derived
values can never inject CSS or markup, embeds the data safely, and writes the
page next to the JSON unless --out is given. Exits 1 with every problem listed
when validation fails. Standard library only.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL_DIR / "assets" / "template.html"

STOPS = 5
STAGES = ("planned", "built")
ORIGINS = ("asked", "implied", "surfaced")

ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
COLOR_RE = re.compile(
    r"#[0-9a-fA-F]{3,8}"
    r"|(rgb|rgba|hsl|hsla|oklch|oklab|lab|lch)\([0-9.,%\s/+-]{1,60}\)"
)
FONT_RE = re.compile(r"[A-Za-z0-9 ,'\"_-]{1,160}")
LENGTH_RE = re.compile(r"[0-9]{1,3}(\.[0-9]{1,2})?(px|rem|em)")
FONTS_URL_RE = re.compile(r"https://fonts\.googleapis\.com/css2\?[A-Za-z0-9=&:;,@+.%_-]{1,600}")
MARKER_RE = re.compile(r"<!--__SCOPE_FONTS__-->|/\*__SCOPE_THEME__\*/|__SCOPE_TITLE__|__SCOPE_DATA__")

SHEET_KEYS = {
    "id",
    "title",
    "stage",
    "source",
    "work",
    "unit",
    "ask",
    "summary",
    "unsure",
    "forecast",
    "first",
    "features",
    "theme",
}
FEATURE_KEYS = {"id", "name", "origin", "quote", "asked", "now", "pick", "unit", "basis", "refs", "needs", "levels"}
NEED_KEYS = {"id", "from", "at", "why"}
LEVEL_KEYS = {"scope", "size", "risk", "uses"}
FORECAST_KEYS = {"days", "monthly", "basis"}
DAYS_KEYS = {"low", "high"}
MONTHLY_KEYS = {"id", "name", "low", "high", "why", "always"}
THEME_KEYS = {"light", "dark", "fonts", "fontsUrl", "radius", "source"}
# The same tokens as the decide skill, so one theme block brands both sheets.
COLOR_TOKENS = {
    "bg",
    "surface",
    "sunken",
    "fg",
    "muted",
    "line",
    "accent",
    "accent-ink",
    "accent-soft",
    "rec",
    "rec-soft",
    "sev-low",
    "sev-med",
    "sev-high",
}
FONT_TOKENS = {"display": "font-display", "body": "font-body", "mono": "font-mono"}

# Sheets quote real prompts and get shared, so one that carries a credential is refused.
SECRETS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Stripe key", re.compile(r"\b[rs]k_(?:live|test)_[0-9A-Za-z]{10,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[0-9A-Za-z]{30,}\b|\bgithub_pat_[0-9A-Za-z_]{30,}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[0-9A-Za-z-]{10,}")),
    ("Slack webhook", re.compile(r"hooks\.slack\.com/services/[0-9A-Za-z/]{20,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("Google OAuth token", re.compile(r"\bya29\.[0-9A-Za-z_-]{20,}")),
    ("JWT", re.compile(r"\beyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,}")),
    ("AI provider key", re.compile(r"\bsk-(?:ant-|proj-|svcacct-)?[0-9A-Za-z_-]{32,}")),
    ("URL with a password", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s:/@]+:[^\s@/]+@")),
)


class SheetError(ValueError):
    """Raised with every validation problem found in a sheet."""

    def __init__(self, problems: list[str]) -> None:
        """Store the problems and build a readable message."""
        self.problems = problems
        super().__init__("\n".join(f"- {p}" for p in problems))


def _check_keys(obj: dict[str, Any], allowed: set[str], where: str, problems: list[str]) -> None:
    """Report unknown keys, so a typo cannot silently drop content."""
    problems.extend(f"{where}: unknown key '{key}'" for key in sorted(set(obj) - allowed))


def _check_text(obj: dict[str, Any], keys: tuple[str, ...], where: str, problems: list[str], *, required: bool) -> None:
    """Report each key that is not a non-empty string, or is missing when required."""
    for key in keys:
        value = obj.get(key)
        if value is None and not required:
            continue
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{where}: '{key}' must be a non-empty string")


def _check_strings(obj: dict[str, Any], key: str, where: str, problems: list[str]) -> None:
    """Report an optional list that holds anything but strings."""
    value = obj.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        problems.append(f"{where}: '{key}' must be a list of strings")


def _check_stop(obj: dict[str, Any], key: str, where: str, problems: list[str], *, lowest: int = 1) -> None:
    """Report a marker that is not a whole stop on the scale."""
    value = obj.get(key)
    if type(value) is not int or not lowest <= value <= STOPS:
        problems.append(f"{where}: '{key}' must be a stop from {lowest} to {STOPS}")


def _check_range(obj: dict[str, Any], where: str, problems: list[str], *, above_zero: bool) -> None:
    """Check that low and high are numbers, in that order."""
    low, high = (obj.get(key) for key in ("low", "high"))
    ends = [n for n in (low, high) if isinstance(n, (int, float)) and not isinstance(n, bool)]
    # Comparing with infinity also refuses NaN.
    if len(ends) != 2 or not 0 <= ends[0] <= ends[1] < math.inf or (above_zero and not ends[0]):
        smallest = "more than 0" if above_zero else "0 or more"
        problems.append(f"{where}: needs 'low' and 'high', {smallest}, with the lower one first")


def _check_forecast(forecast: object, problems: list[str]) -> set[str]:
    """Check what the page forecasts from, and return the ids that a stop can use."""
    if forecast is None:
        return set()
    if not isinstance(forecast, dict):
        problems.append("forecast: must be an object")
        return set()
    _check_keys(forecast, FORECAST_KEYS, "forecast", problems)
    basis = forecast.get("basis")
    if not isinstance(basis, list) or not basis or not all(isinstance(b, str) and b.strip() for b in basis):
        problems.append("forecast: 'basis' must say what it rests on, as a list of strings")
    if "days" in forecast:
        days = forecast["days"] if isinstance(forecast["days"], dict) else {}
        _check_keys(days, DAYS_KEYS, "forecast.days", problems)
        _check_range(days, "forecast.days", problems, above_zero=True)
    monthly = forecast.get("monthly", [])
    if not isinstance(monthly, list):
        problems.append("forecast: 'monthly' must be a list")
        return set()
    seen: set[str] = set()
    for i, cost in enumerate(monthly):
        _check_cost(cost, f"forecast.monthly[{i}]", seen, problems)
    return seen


def _check_cost(cost: object, where: str, seen: set[str], problems: list[str]) -> None:
    """Check one thing that costs money every month, and record its id in seen."""
    if not isinstance(cost, dict):
        problems.append(f"{where}: must be an object")
        return
    _check_keys(cost, MONTHLY_KEYS, where, problems)
    _check_text(cost, ("name", "why"), where, problems, required=True)
    _check_range(cost, where, problems, above_zero=False)
    if not isinstance(cost.get("always", False), bool):
        problems.append(f"{where}: 'always' must be true or false")
    cid = cost.get("id")
    if not isinstance(cid, str) or not ID_RE.fullmatch(cid):
        problems.append(f"{where}: 'id' must be lowercase letters, digits, hyphens")
    elif cid in seen:
        problems.append(f"{where}: duplicate id '{cid}'")
    else:
        seen.add(cid)


def _check_uses(features: list[Any], costs: set[str], problems: list[str]) -> None:
    """Report a stop that uses something with no price, because the page would leave it out."""
    for i, feature in enumerate(features):
        levels = feature.get("levels") if isinstance(feature, dict) else None
        for j, level in enumerate(levels if isinstance(levels, list) else []):
            uses = level.get("uses", []) if isinstance(level, dict) else []
            if not isinstance(uses, list) or not all(isinstance(use, str) and use in costs for use in uses):
                problems.append(f"features[{i}].levels[{j}]: 'uses' must be a list of ids from forecast.monthly")


def _check_levels(levels: object, where: str, problems: list[str]) -> None:
    """Check the five stops: concrete text, and sizes that never shrink."""
    if not isinstance(levels, list) or len(levels) != STOPS:
        problems.append(f"{where}: 'levels' needs exactly {STOPS} stops, smallest first")
        return
    previous = 0.0
    for i, level in enumerate(levels):
        spot = f"{where}.levels[{i}]"
        if not isinstance(level, dict):
            problems.append(f"{spot}: must be an object")
            continue
        _check_keys(level, LEVEL_KEYS, spot, problems)
        _check_text(level, ("scope",), spot, problems, required=True)
        _check_text(level, ("risk",), spot, problems, required=False)
        size = level.get("size")
        # The range also refuses NaN and Infinity, which json.loads accepts and JSON.parse does not.
        if isinstance(size, bool) or not isinstance(size, (int, float)) or not 0 <= size < math.inf:
            problems.append(f"{spot}: 'size' must be a number, 0 or more")
            continue
        if size < previous:
            problems.append(f"{spot}: a bigger stop cannot be smaller than the one before it")
        previous = size


def _check_origin(feature: dict[str, Any], where: str, problems: list[str]) -> None:
    """Check that the origin is known and that its evidence matches it."""
    origin = feature.get("origin")
    if origin not in ORIGINS:
        problems.append(f"{where}: 'origin' must be one of {', '.join(ORIGINS)}")
    if origin == "asked" and not feature.get("quote"):
        problems.append(f"{where}: an 'asked' feature needs the 'quote' that asks for it")
    if origin == "surfaced" and feature.get("asked") != 1:
        problems.append(f"{where}: a 'surfaced' feature was not asked for, so 'asked' must be 1")


def _check_needs(needs: object, where: str, problems: list[str]) -> None:
    """Check the shape of each need. Stop 1 of the other feature is always there, so nothing can need it."""
    if not isinstance(needs, list):
        problems.append(f"{where}: 'needs' must be a list")
        return
    for i, need in enumerate(needs):
        spot = f"{where}.needs[{i}]"
        if not isinstance(need, dict):
            problems.append(f"{spot}: must be an object")
            continue
        _check_keys(need, NEED_KEYS, spot, problems)
        _check_text(need, ("id", "why"), spot, problems, required=True)
        for key, lowest in (("from", 1), ("at", 2)):
            _check_stop(need, key, spot, problems, lowest=lowest)


def _check_needed(features: list[Any], seen: set[str], problems: list[str]) -> None:
    """Report a need that points at the feature itself, or at nothing on the sheet."""
    for i, feature in enumerate(features):
        needs = feature.get("needs") if isinstance(feature, dict) else None
        for need in needs if isinstance(needs, list) else []:
            wanted = need.get("id") if isinstance(need, dict) else None
            if isinstance(wanted, str) and (wanted not in seen or wanted == feature.get("id")):
                problems.append(f"features[{i}]: 'needs' names '{wanted}', which is not another feature on this sheet")


def _check_feature(feature: object, i: int, seen: set[str], problems: list[str]) -> None:
    """Validate one feature and record its id in seen to catch duplicates."""
    where = f"features[{i}]"
    if not isinstance(feature, dict):
        problems.append(f"{where}: must be an object")
        return
    fid = feature.get("id")
    if not isinstance(fid, str) or not ID_RE.fullmatch(fid):
        problems.append(f"{where}: 'id' must be lowercase letters, digits, hyphens")
    elif fid in seen:
        problems.append(f"{where}: duplicate feature id '{fid}'")
    else:
        seen.add(fid)
        where = f"features[{i}] ({fid})"
    _check_keys(feature, FEATURE_KEYS, where, problems)
    _check_text(feature, ("name", "basis"), where, problems, required=True)
    _check_text(feature, ("quote", "unit"), where, problems, required=False)
    _check_stop(feature, "asked", where, problems)
    _check_stop(feature, "now", where, problems)
    if "pick" in feature:
        _check_stop(feature, "pick", where, problems)
    _check_origin(feature, where, problems)
    _check_strings(feature, "refs", where, problems)
    _check_needs(feature.get("needs", []), where, problems)
    _check_levels(feature.get("levels"), where, problems)


def _check_palette(palette: object, where: str, problems: list[str]) -> None:
    """Check a palette holds only known tokens and plain colors."""
    if not isinstance(palette, dict):
        problems.append(f"{where}: must be an object")
        return
    for token, value in palette.items():
        if token not in COLOR_TOKENS:
            problems.append(f"{where}: unknown token '{token}'")
        elif not isinstance(value, str) or not COLOR_RE.fullmatch(value):
            problems.append(f"{where}.{token}: not a plain CSS color")


def _check_theme(theme: object, problems: list[str]) -> None:
    """Validate the DESIGN.md theme: plain colors, font stacks, lengths only."""
    if theme is None:
        return
    if not isinstance(theme, dict):
        problems.append("theme: must be an object")
        return
    _check_keys(theme, THEME_KEYS, "theme", problems)
    for mode in ("light", "dark"):
        _check_palette(theme.get(mode, {}), f"theme.{mode}", problems)
    fonts = theme.get("fonts", {})
    if not isinstance(fonts, dict):
        problems.append("theme.fonts: must be an object")
        fonts = {}
    for role, value in fonts.items():
        if role not in FONT_TOKENS:
            problems.append(f"theme.fonts: unknown role '{role}' (allowed: display, body, mono)")
        elif not isinstance(value, str) or not FONT_RE.fullmatch(value):
            problems.append(f"theme.fonts.{role}: not a plain font stack")
    for key, pattern, wanted in (
        ("fontsUrl", FONTS_URL_RE, "a Google Fonts css2 stylesheet URL"),
        ("radius", LENGTH_RE, "a length like '8px' or '0.5rem'"),
    ):
        value = theme.get(key)
        if value is not None and (not isinstance(value, str) or not pattern.fullmatch(value)):
            problems.append(f"theme.{key}: must be {wanted}")


def _walk(node: object, path: str = "sheet") -> Iterator[tuple[str, str]]:
    """Yield every string in the sheet with the path that leads to it."""
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for key, child in node.items():
            yield from _walk(child, f"{path}.{key}")
    elif isinstance(node, list):
        for i, child in enumerate(node):
            yield from _walk(child, f"{path}[{i}]")


def _check_secrets(sheet: dict[str, Any], problems: list[str]) -> None:
    """Report where a credential sits and its kind, never its value."""
    problems.extend(
        f"{path}: looks like a credential ({kind}); remove it from the sheet"
        for path, text in _walk(sheet)
        for kind, pattern in SECRETS
        if pattern.search(text)
    )


def validate(sheet: object) -> None:
    """Raise SheetError listing every problem in the sheet; return None when valid."""
    if not isinstance(sheet, dict):
        raise SheetError(["sheet: top level must be a JSON object"])
    problems: list[str] = []
    _check_keys(sheet, SHEET_KEYS, "sheet", problems)
    sid = sheet.get("id")
    if not isinstance(sid, str) or not ID_RE.fullmatch(sid):
        problems.append("sheet: 'id' must be lowercase letters, digits, hyphens (it keys saved choices)")
    if sheet.get("stage") not in STAGES:
        problems.append(f"sheet: 'stage' must be one of {', '.join(STAGES)}")
    _check_text(sheet, ("title", "source", "work", "unit", "ask"), "sheet", problems, required=True)
    _check_text(sheet, ("summary",), "sheet", problems, required=False)
    _check_strings(sheet, "unsure", "sheet", problems)
    features = sheet.get("features")
    if not isinstance(features, list) or not features:
        problems.append("sheet: 'features' must be a non-empty list")
        features = []
    # A missing one is fine, so any count that passes stands in. The page draws no headings.
    first = sheet.get("first", 1)
    if type(first) is not int or first < 1:
        problems.append("sheet: 'first' must be a whole number, 1 or more")
    seen: set[str] = set()
    for i, feature in enumerate(features):
        _check_feature(feature, i, seen, problems)
    _check_needed(features, seen, problems)
    _check_uses(features, _check_forecast(sheet.get("forecast"), problems), problems)
    _check_theme(sheet.get("theme"), problems)
    _check_secrets(sheet, problems)
    if problems:
        raise SheetError(problems)


def theme_css(theme: dict[str, Any]) -> str:
    """Return CSS that overrides template tokens with validated theme values."""
    light = [f"--{token}: {value};" for token, value in theme.get("light", {}).items()]
    light += [f"--{FONT_TOKENS[role]}: {value};" for role, value in theme.get("fonts", {}).items()]
    if theme.get("radius"):
        light.append(f"--radius: {theme['radius']};")
    parts = [f":root {{ {' '.join(light)} }}"] if light else []
    dark = " ".join(f"--{token}: {value};" for token, value in theme.get("dark", {}).items())
    if dark:
        parts.append(f'@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ {dark} }} }}')
        parts.append(f':root[data-theme="dark"] {{ {dark} }}')
    return "\n".join(parts)


def render(sheet: dict[str, Any], template: str) -> str:
    """Return the finished page for a validated sheet, in plain ASCII so no viewer can misread its encoding."""
    theme = sheet.get("theme") or {}
    fonts_url = theme.get("fontsUrl")
    data = json.dumps({k: v for k, v in sheet.items() if k != "theme"})
    # Keep the JSON inert inside <script>: no "</script>" and no "<!--".
    for char, escaped in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026")):
        data = data.replace(char, escaped)
    values = {
        "__SCOPE_TITLE__": html.escape(sheet["title"]).encode("ascii", "xmlcharrefreplace").decode("ascii"),
        "<!--__SCOPE_FONTS__-->": f'<link rel="stylesheet" href="{html.escape(fonts_url)}">' if fonts_url else "",
        "/*__SCOPE_THEME__*/": theme_css(theme),
        "__SCOPE_DATA__": data,
    }
    if sorted(MARKER_RE.findall(template)) != sorted(values):
        msg = f"template must contain each marker exactly once: {', '.join(values)}"
        raise RuntimeError(msg)
    # One pass, so sheet text that looks like a marker is never expanded.
    return MARKER_RE.sub(lambda match: values[match.group()], template)


def main(argv: list[str] | None = None) -> int:
    """Validate SHEET.json and write the page; return a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sheet", type=Path, help="scope sheet JSON")
    parser.add_argument("--out", type=Path, help="output .html (default: next to the JSON)")
    args = parser.parse_args(argv)
    try:
        sheet = json.loads(args.sheet.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # ValueError covers bad JSON and bad UTF-8
        sys.stderr.write(f"Could not read {args.sheet}: {exc}\n")
        return 1
    try:
        validate(sheet)
    except SheetError as exc:
        sys.stderr.write(f"{args.sheet} has {len(exc.problems)} problem(s):\n{exc}\n")
        return 1
    out = args.out or args.sheet.with_suffix(".html")
    out.write_text(render(sheet, TEMPLATE.read_text(encoding="utf-8")), encoding="utf-8")
    sys.stdout.write(f"{out}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
