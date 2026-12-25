# One changed line, followed everywhere

App Goblin says that when a skill changes at its source, every place that uses it hears about it. This page follows one line to see whether that's true.

**It was run on December 25, 2026, with local copies.** The source, App Goblin and sgsg were copies of the real repos. The two repos that ask for updates were made up, on a pretend GitHub that keeps real git repos. So the comparing, the copying and the pull requests' words were real. GitHub, the weekly jobs and the key weren't part of it.

## What happened

One line was added at the end of the `stay-green` skill at the source, in commit `163e226`.

| Place | How it heard | What it got | Time |
|---|---|---|---|
| Everyone | The check named `stay-green` as changed for App Goblin and older in sgsg, with the command for each | Nothing yet | 3.3 s |
| 1. App Goblin's bundle | `sync_skills.py --commit` | The new file, byte for byte | 3.0 s |
| 2. sgsg | `sync_skills.py --into` its folder | The new file, byte for byte | 3.2 s |
| A new app from sgsg | It was generated afterwards | The new file, byte for byte | 0.4 s |
| 3. A repo with an older copy | A pull request | The new file, byte for byte, on a branch | 1.6 s for both repos |
| 4. A repo that had edited the skill | A pull request with a question | Its own file, unchanged, with both versions side by side | |

Then the check ran once more. It had nothing left to say about `stay-green`.

The scripts took about 12 seconds in all. In real life the wait is for the weekly jobs and for the pull requests: up to a week until the check sees the change, and then a review for each place.

## What it brought to light

- **A question can't be merged to "take the new versions".** The pull request for the edited repo ended with the same words as an update. It now ends with words of its own.
- **Three skills in sgsg match no version at the source,** because they were fixed there only. [#754](https://github.com/Geoffe-Ga/app-goblin/issues/754) brings those fixes back.

## What's still to be seen

- The two weekly jobs on GitHub, [#738](https://github.com/Geoffe-Ga/app-goblin/issues/738) and [#746](https://github.com/Geoffe-Ga/app-goblin/issues/746).
- The updates in two real repos, with a real key. GitHub should open a pull request whose one commit changes no file. Nothing here has tried that on GitHub itself.

[#193](https://github.com/Geoffe-Ga/app-goblin/issues/193) stays open for both.

## Do it again

A test follows a line through small repos on every change to App Goblin:

```bash
python3 -m pytest --no-cov tests/skill_updates/test_everywhere.py
```
