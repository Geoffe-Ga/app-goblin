# Who reaches the start skill

Claude picks a skill from its description alone. CI checks that the ways of asking are still in the start skill's description. Whether Claude then picks it takes a model, so this check is run by hand.

Run it before a release, and after any skill's description changes.

## Run it

1. Print what Claude sees of each skill:

   ```bash
   python3 -c "
   import glob, yaml
   for path in sorted(glob.glob('plugin/skills/*/SKILL.md')):
       skill = yaml.safe_load(open(path, encoding='utf-8').read().split('---\n', 2)[1])
       print('-', skill['name'], ':', skill['description'])"
   ```

2. Give that list and the messages below to a fresh Claude session, without the last column. Ask which one skill it would load first for each message, or none, as if each were the first message of a new session.
3. Compare the answers with the last column, and add a line under "Runs".

A miss in the first table means that a person asks in their own words and nothing happens. Change the description, and run it again. One run can differ from the next, so run a surprising answer twice before you act on it.

## Messages that should reach it

| Message | Skill |
|---|---|
| build me an app | start |
| where were we | start |
| I want to make an app that tracks my plants | start |
| I've got an idea, something like Uber but for dog walkers | start |
| ok let's keep going with the booking app | start |
| let's pick up my salon project again | start |
| what's next? | start |
| my nephew started this website with some AI tool and it's a mess, can you sort it out | start |
| open App Goblin | start |

## Messages that shouldn't

| Message | Skill |
|---|---|
| what's a good app name? | none |
| suggest five names for my dog-walking app | none |
| Can you explain what an API is? | none |
| Which app is better for notes, Notion or Obsidian? | none |
| how do people usually make money from apps? | none |
| there's a typo in the footer, fix it | none |
| which version of App Goblin is this? | version |
| this is overscoped, cut it down | scope-slider |
| help me decide between Postgres and SQLite for my app | decide or architectural-decisions |

## Runs

| Date | Skills in the list | Result |
|---|---|---|
| Dec 25, 2026 (UTC) | 12, before the description named websites | All 18 as wanted |
| Dec 25, 2026 (UTC) | 14 | All 18 as wanted. "what's next?" and "my salon project" were the least sure, because neither says "app" |
