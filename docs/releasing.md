# Releasing App Goblin

People who installed the plugin keep the copy they have until its version number goes up. So a change reaches them only with a release, and every release needs a higher number.

## Release

Start from an up-to-date `main` with its full history, and pick the next number: `0.2.0` for something new, `0.1.1` for repairs only.

```bash
git switch -c release/0.2.0
./scripts/release.sh 0.2.0
git diff
```

Before that, run `python3 plugin/scripts/cost_note.py check`. If a price was read more than 90 days ago, read its page again and correct `plugin/references/costs.md` in a pull request of its own.

Also run `./scripts/check_directory.sh`. It lists what Claude's directory would still ask for, and [the checklist](directory/checklist.md) says what to do about each one.

The script raises the number in the plugin and the package, and writes the entry in `CHANGELOG.md` from the titles of the pull requests merged since the last release. It refuses a number that isn't higher, and it commits nothing.

It also refuses while a skill that changed fails one of its [recorded situations](../tests/situations/README.md). Fix the skill, or change the recording if the new answer is the right one. It names each changed skill that has no situations, and those need a look by hand. A replay is free. It can't show whether Claude would follow a skill, because no AI model takes part.

Read the entry and fix any line a newcomer wouldn't follow. Then commit, and open a pull request titled `chore(release): 0.2.0`. It passes the same gates as any other. The release is out when it merges.

## Undo a bad release

There's no button that takes a release back, and going back to a lower number reaches nobody. So undo the change, then release a higher number.

**When you know which change is bad,** revert its commit, then release:

```bash
git switch -c undo/0.2.0
git revert --no-edit <commit>
./scripts/release.sh 0.2.1
```

**When you don't,** take back every change to the plugin that the bad release brought. This example undoes 0.2.0:

<!-- tests/test_release.py runs this block as it's written. -->
```bash
git switch -c undo/0.2.0
manifest=plugin/.claude-plugin/plugin.json
bad=$(git log -1 --format=%H -G'"version": "0\.2\.0"' -- $manifest)
before=$(git log -1 --format=%H -G'"version":' "$bad^" -- $manifest)
git revert --no-edit $(git rev-list "$before..$bad^" -- plugin app_goblin)
./scripts/release.sh 0.2.1
```

Don't revert the release commit itself. That lowers the number, and the script could then hand out one that people already have.

Commit the three files the script changed and open a pull request titled `chore(release): 0.2.1`. Changes that were good can come back later, one at a time.
