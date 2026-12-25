"""Say which step an app is on, why, and what comes next, in JSON.

Exit codes: 0 done, 1 the folder or GitHub can't be read, 2 wrong command, 3 repo
out of reach. A place that can't be read is never reported as a new app.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from goblin.github.client import API, Client, GitHubError
from goblin.github.repo import OutOfReachError, repo_name
from goblin.state.look import look_in_folder, look_in_repo
from goblin.state.steps import Found, name_the_step

SKILLS = Path(__file__).resolve().parent.parent / "skills"


def build_parser() -> argparse.ArgumentParser:
    """Describe the two places to look."""
    parser = argparse.ArgumentParser(description=__doc__)
    place = parser.add_mutually_exclusive_group(required=True)
    place.add_argument("--folder", type=Path, help="the app's folder on this computer")
    place.add_argument("--repo", type=repo_name, help="the app's repo, as owner/name")
    return parser


def look(options: argparse.Namespace, api: str) -> Found:
    """Look in the place that was named."""
    if options.repo is None:
        return look_in_folder(options.folder)
    return look_in_repo(Client(options.key, api), options.repo)


def skill_here(name: str, skills: Path = SKILLS) -> str | None:
    """Return the skill's name if this version of the plugin has it."""
    return name if (skills / name / "SKILL.md").is_file() else None


def main(argv: list[str] | None = None, api: str = API) -> int:
    """Print the step, or say what couldn't be read."""
    options = build_parser().parse_args(argv)
    options.key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if options.repo and not options.key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    try:
        step = name_the_step(look(options, api))
    except (OutOfReachError, GitHubError) as error:
        print(error, file=sys.stderr)
        return 3 if isinstance(error, OutOfReachError) else 1
    except OSError as error:
        print(f"Can't read {error.filename}: {error.strerror}.", file=sys.stderr)
        return 1
    answer = step.as_dict() | {"skill": skill_here(step.skill)}
    print(json.dumps(answer, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
