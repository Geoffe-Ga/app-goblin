---
name: file-epic
description: >-
  App Goblin's Epic step. Use when the start skill names this one, or someone
  says "plan the epic".
---

# Plan the epic

Turn the scoped plan into issues that a fresh thread can build one at a time, with nothing but the issue to go by.

Not sure which step this is? Use the `start` skill first.

## 1. Make sure it's time

Run this with the message that said yes to the scope:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/spec.py" ready --folder path/to/the/clone --message ID
```

If it exits with anything but 0, tell the person what it says and stop there. The repo has to be set up too, because issues name files and scripts that are really there. Work in a clone of it.

## 2. Split the plan

Read `SPEC.md`, `SCOPE.md` and `DECISIONS.md` in `docs/goblin`, and look through the repo, so you know which folders and scripts it has. Then use the `spec-decomposition` skill, from its step 1 to its step 6, with `SPEC.md` as the spec. Leave its later steps alone, because the script below does them.

- **A working skeleton first.** The first issue makes one small action work all the way, from the screen to the saved data and back, with made-up answers for the rest. For a web app, build what [this skeleton](../../packs/web-app/skeleton.md) says. After that, one real part at a time.
- **Only what's in the plan.** What's under "Not in this version" gets no issue, however useful it looks. If something is missing, say so to the person instead.
- **One small pull request each.** If you can't say in a sentence how anyone would check it, split it.
- **The number in the scope is a guess.** Don't pad the list to reach it, or squeeze it to stay under it.

If `docs/goblin/epic.json` is there already, change that one. Never start over.

## 3. Write the data, then make the pages

Write `docs/goblin/epic.json` in the form of [this example](references/epic-data.md). Then run:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/file_epic.py" write --folder path/to/the/clone
```

It makes a page for each epic and each issue in `docs/goblin/epic`. The list for the person is `EPIC.md`, and the risky changes on it are in `RISKS.md` too. If it exits with anything but 0, nothing was written: fix each line it names in `epic.json`. A file it can't find is a mistake in the plan, so don't just take the name out.

**Never edit the pages.** Change `epic.json` and run the script again.

Leave out passwords, keys and the names of private people. Everyone who can read the repo can read this.

## 4. Read one as a stranger

Before anyone else sees the plan, open the page of an issue from the middle of it, and forget the rest. Would you know what to build, where, and when it's done? If you'd have to ask, fix it, and look for the same gap in the others.

## 5. Look for what's risky

Go through the issues once more, only for this. A risky change that isn't on the list stops the build later and waits for the person, so a gap here costs them more than a long list.

- **A new package** counts, and so does the first place that keeps anything about people.
- **Say it about their app:** what changes, the worst that could happen, and whether it can be undone. Don't soften the worst.
- **Never add a risk just in case.** A yes to something that isn't in the issue would let it in.

Change `epic.json` and make the pages again.

## 6. Ask for one yes

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/file_epic.py" show --folder path/to/the/clone
```

It notes which version they're about to see, and prints it: the risky changes first, and then every issue in order. Show them all of it, word for word, as a page or a file if the chat is too small for it. Never shorten the risky part. In a repo, push `docs/goblin` first, so they can read it there too.

Just before you write the message that asks for their yes, get the one idea to explain at this stop, as [the page on recommending](../../references/teaching.md) shows:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/next_idea.py" epic --folder path/to/the/clone
```

Then ask, and wait. When they say yes, record it with `approvals.py record epic`, the way the `start` skill says. The one yes covers everything on the list, so don't ask about single issues.

If they want something changed, change `epic.json`, run `write` and `show` again, and ask again. An older yes doesn't cover a changed list, and the scripts know the difference.

## 7. File them

First check that the yes still counts:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" check epic --folder path/to/the/clone --message ID --file EPIC.md --file RISKS.md --file epic.json
```

Then file the epics and issues with step 8 of `spec-decomposition`. Use each page's text without its title, and the ID as the marker, like `E1.2`.
