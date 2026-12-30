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

If it exits with anything but 0, tell the person what it says and stop there. The repo has to be set up too, because issues name files and scripts that are really there. Work in a clone of it, with the main branch up to date, and run its checks once. If they fail before anything is built, fix that first or make it the first issue. No issue can end on green checks otherwise.

## 2. Split the plan

Read `SPEC.md`, `SCOPE.md` and `DECISIONS.md` in `docs/goblin`, and look through the repo, so you know which folders and scripts it has. Then use the `spec-decomposition` skill, from its step 1 to its step 4, with `SPEC.md` as the spec. Leave its later steps alone. The script below writes the rules that every issue has, and files them.

**Settle what doesn't fit before you split.** If `SPEC.md` and `DECISIONS.md` disagree, or something is too open to say when it's done, ask the person now. A small gap that's easy to change later needs no question: choose, and tell them with the list.

- **A working skeleton first.** The first issue makes one small action work all the way, from the screen to the saved data and back, with made-up answers for the rest. For a web app, build what [this skeleton](../../packs/web-app/skeleton.md) says. After that, one real part at a time.
- **A half-built app has its skeleton already.** Plan only what it lacks. `SPEC.md` marks what's in the app today. Something the app has and the plan doesn't keep needs an issue of its own that takes it out, with a risk that says who would miss it.
- **Only what's in the plan.** What's under "Not in this version" gets no issue, however useful it looks. If something is missing, say so to the person instead.
- **Nothing that's on hold.** `SCOPE.md` names what waits for their word under "What waits for your word", and the script refuses an issue for it. When they give their word, run `scope.py go`, get a new yes to the scope, and add the issues with new IDs. The list changed then, so it needs a new `epic` yes too.
- **One small pull request each.** If you can't say in a sentence how anyone would check it, split it.
- **Real behavior and its tests together.** No issue is only for tests, clean-up or polish, unless the plan asks for it.
- **The number in the scope is a guess.** Don't pad the list to reach it, or squeeze it to stay under it.

If `docs/goblin/epic.json` is there already, change that one. Never start over.

## 3. Write the data, then make the pages

Write `docs/goblin/epic.json` in the form of [this example](references/epic-data.md). Then run:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/file_epic.py" write --folder path/to/the/clone
```

It makes a page for each epic and each issue in `docs/goblin/epic`. The list for the person is `EPIC.md`, and the risky changes on it are in `RISKS.md` too. If it exits with anything but 0, nothing was written: fix each line it names in `epic.json`. A file it can't find is a mistake in the plan, so don't just take the name out.

**Never edit the pages.** Change `epic.json` and run the script again.

Leave out passwords, keys and the names of private people. Everyone who can read the repo can read this, and it may be public one day. So leave out what you read in a private place of theirs too, like another repo, a mail or a document. If the plan can't do without such a fact, ask them before you write it down.

## 4. Read one as a stranger

Before anyone else sees the plan, open the page of an issue from the middle of it, and forget the rest. Would you know what to build, where, and when it's done? If you'd have to ask, fix it, and look for the same gap in the others.

## 5. Look for what's risky

Go through the issues once more, only for this. A risky change that isn't on the list stops the build later and waits for the person, so a gap here costs them more than a long list.

- **A new package** counts, and so does the first place that keeps anything about people. Before you name one, check it with `safety.py package`, as [words from outside](../../references/outside-words.md) shows, and put that command in the issue too.
- **Say it about their app:** what changes, the worst that could happen, and whether it can be undone. Don't soften the worst.
- **Never add a risk just in case.** A yes to something that isn't in the issue would let it in.

Change `epic.json` and make the pages again.

## 6. Ask for one yes

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/file_epic.py" show --folder path/to/the/clone
```

It notes which version they're about to see, and prints it: the risky changes first, and then every issue in order. Show them all of it, word for word, as a page or a file if the chat is too small for it. Never shorten the risky part. Push `docs/goblin` to a branch of its own first, so they can read it on GitHub too.

Just before you write the message that asks for their yes, get the one idea to explain at this stop, as [the page on recommending](../../references/teaching.md) shows:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/next_idea.py" epic --folder path/to/the/clone
```

Put the message together in this order: what you decided for them and why, in a line each, then the list, then the idea, then one question. The list is the recommendation, so it needs no four parts.

Then ask, and wait. When they say yes, record it with `approvals.py record epic`, the way the `start` skill says. The one yes covers everything on the list, so don't ask about single issues.

If they want something changed, change `epic.json`, run `write` and `show` again, and ask again. An older yes doesn't cover a changed list, and the scripts know the difference.

## 7. File them

The list has to be on the app's main branch first, because the merge gate reads it there. Put all of `docs/goblin` in one pull request, with `state.json`, which now holds the yes, and merge it the way this repo merges. Then run this with the message that said yes to the epic:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/file_epic.py" file owner/name --folder path/to/the/clone --message ID
```

It files each epic and its issues in order, with the labels that a picker looks for, and links them. It checks the yes itself, and files nothing if the list changed since.

**Run it as often as you like.** Every issue carries its ID in a hidden line, so nothing is filed twice. If it stops halfway, run the same command again.

Tell the person what it prints, in your own words. Two of its lines need an answer from them:

- **Changed by hand on GitHub:** somebody gave an issue other words than the plan has. Show both, and ask which ones hold.
- **Not in the plan anymore:** an issue is still open that the plan dropped. Ask before you close it.

### When the plan can't be in the repo

A private plan can't go in a repo that others can read, and the script only files a list that's on the main branch. So use the `spec-decomposition` skill for all of it, with the plan in its folder as the spec. What's different then:

- **Everyone who can read the repo can read the issues.** Leave out what made the plan private, and say what an issue needs from it in other words.
- **They see all of it first.** Show the list with its risky changes, as in step 6, and file nothing before their yes.
- **What's built already gets no issue.** Say in the epic which pull requests did it.
- **What waits for their word** gets the label `blocked`, with what it waits for in its first line, or no issue at all. Ask which.
- **Build them with the `drain` skill.** The lane goes by a plan on the main branch.

## 8. Say what comes first

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/next_issue.py" owner/name
```

It names the first open issue that they agreed to and that waits for nothing. Each one before it that has to wait comes with a reason, like a `blocked` label or an issue that isn't merged. An issue by a stranger is never next, whatever its labels say.

Tell the person which one gets built first, by what it does and not by its number alone. If something is on hold, say in a line what waits and for which word.
