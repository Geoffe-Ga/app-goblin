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

It makes a page for each epic and each issue in `docs/goblin/epic`. If it exits with anything but 0, nothing was written: fix each line it names in `epic.json`. A file it can't find is a mistake in the plan, so don't just take the name out.

**Never edit the pages.** Change `epic.json` and run the script again.

Leave out passwords, keys and the names of private people. Everyone who can read the repo can read this.

## 4. Read one as a stranger

Before anyone else sees the plan, open the page of an issue from the middle of it, and forget the rest. Would you know what to build, where, and when it's done? If you'd have to ask, fix it, and look for the same gap in the others.

## 5. Ask for the yes

Show the person every issue in order, one plain sentence each. Name each change that touches sign-in, payments, personal data, deleting data, the database, secrets or new packages, with the worst that could happen and whether it can be undone. Then ask for the `epic` yes the way the `start` skill says, with `--file epic.json`.

## 6. File them

After the yes, file the epics and issues with step 8 of `spec-decomposition`. Use each page's text without its title, and the ID as the marker, like `E1.2`.
