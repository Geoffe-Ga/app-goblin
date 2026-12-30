"""The web app pack names a weekly check only while a new app really gets it."""

import json
import re
from pathlib import Path

from goblin.setup.starter import LEFT_OUT, PACKAGES

PACK = Path(__file__).parents[2] / "plugin" / "packs" / "web-app" / "pack.json"
WEEKLY = ".github/workflows/mutation.yml"
# The first release of the generator that leaves the weekly mutation run out.
WITHOUT_IT = (1, 1, 1)


def test_the_pack_promises_a_weekly_run_only_if_the_generator_adds_one() -> None:
    """Moving to a newer generator would otherwise leave a promise that isn't kept."""
    listed = PACKAGES.read_text(encoding="utf-8")
    [version] = re.findall(r"^start-green-stay-green==([\d.]+) ", listed, re.MULTILINE)
    is_added = tuple(map(int, version.split("."))) < WITHOUT_IT

    pack = json.loads(PACK.read_text(encoding="utf-8"))
    promised = ["Weekly" in language["checks"] for language in pack["languages"]]

    assert promised == [is_added] * len(promised)
    assert WEEKLY not in LEFT_OUT
