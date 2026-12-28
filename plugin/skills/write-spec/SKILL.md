---
name: write-spec
description: >-
  App Goblin's Spec step. Use when the start skill names this one, or someone
  says "write the full spec", "spec out my app" or "redo the spec".
---

# Write the spec

Write down the widest useful version of the app. It's too much on purpose: cutting a full plan down works better than growing a thin one, and the scope slider does the cutting next.

Not sure which step this is? Use the `start` skill first.

## 1. Read what's settled

Read `docs/goblin/IDEA.md` with the interview's answers in it, and `docs/goblin/DECISIONS.md`. The spec builds on both, and changes neither. If two of them disagree, ask the person which one holds.

First see whether both are theirs. Name the messages that say yes to them, which you can read yourself:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" check interview --folder path/to/the/app --message ID
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" check decisions --folder path/to/the/app --message ID
```

If the first one exits with anything but 0, tell them why and go back to the `interview` skill's play-back. If the second one does, tell them why, show them `DECISIONS.md` and get their yes the way the `start` skill says.

Then see whether App Goblin can build what they settled on. A decision can turn a web page into something else, like a plugin or a phone app. KIND is what it runs on now, in a word like `web-app`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/packs.py" ready KIND
```

If it exits with anything but 0, planning still works, and the path ends at the scope. Tell them now, before you list a feature: what it says, and what they can do with the plan then. Ask whether they want the whole plan, and wait, unless they've already said so about this same kind.

If `docs/goblin/spec.json` is there already, change that one. Never start over. One from an older version of this skill can lack parts that the script now asks for: fill in the ones it names, and leave the rest as it is.

## 2. Look up what you don't know

What you remember about prices, limits and rules may be old. Look it up before the spec rests on it, as [research](references/research.md) says. What you can't find goes in the spec as not known yet.

## 3. List the features

A feature is something the person could name, and could ask to leave out. List every one that would be useful, in three groups:

- **Asked:** they said it, in the idea, an answer or a decision. Quote their words.
- **Needed:** they didn't say it, and the app isn't safe or usable without it.
- **Added:** you'd suggest it.

Put the ones that matter most first: the slider opens on the first five, so those are the ones the app is nothing without. If the app comes in two parts, start each name in the second part with a word for it, like "Later: ", so they can tell the parts apart on the slider. Name the answers and decisions that each one carries out. One about the whole app, like where it runs, goes with the feature that would change with it.

Think past the first screen: signing in, who may see what, empty pages, mistakes, getting data out, deleting an account, backups and what it costs to run.

## 4. Give each one five sizes

| Size | What it holds |
|---|---|
| Skeletal | Not in the app, or the barest version that runs |
| Lean | The main path only |
| Solid | The failures that real use will hit |
| Thorough | The likely edge cases |
| Bloated | Everything anyone could want from it |

- Each size says what it **adds** to the one before, as something a person could see or do. "Add a phone number" works. "Better forms" doesn't, and neither does "Redis and a job queue": the script refuses a size that only names technology. How it's built comes later, in the issues.
- What a decision settled holds at every size. If they chose sign-in by email, no size drops it.
- "Done means" is what someone could check when it's built. The smallest size that adds anything needs a line, because it may be the one they pick.
- Count in pieces of work, each about one small pull request. The data calls that number `issues`. The number is the total up to that size. It's a guess, so say so when you show it.
- Add a **risk** where a small size leaves out something that protects people or their data.
- Name what a size **uses** that costs money every month. For now that's a database, for anything the app has to remember. If the app needs no server, or only from some size on, [say that too](references/spec-data.md).
- Say what it **needs** from another feature, like merging by itself needs a review. A cut that breaks that then brings up a warning.

**If the app is there already,** read its code and say for each feature which size it has `today`, and in which files you saw it. The `slider` command looks those files up.

- Go by what the code does, not by its README or its button labels. A size counts when all of it works, so half a feature is the size before. What works on the server and has no button yet counts too, and the button goes into a bigger size.
- List what's in the app that nobody asked for too, as `added`. Leave its Skeletal empty and put what's there at Lean, so they can take it out.
- A feature the app hasn't got has no `today`, and its Skeletal is empty.
- The app may do less than they settled on, like showing everyone's phone number. Size it as it is, and say in the `risk` what that breaks.
- Count the work for the whole size, built or not. The plan says how much is left.

Then pick the size you'd build, and say why in a sentence. The slider shows it beside the size they asked for, and they decide.

## 5. Write the data, then make the page

Write `docs/goblin/spec.json` in the form of [this example](references/spec-data.md). Then run:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/spec.py" write --folder path/to/the/app
```

It makes `docs/goblin/SPEC.md`. If it exits with anything but 0, nothing was written: fix each line it names in `spec.json`.

Then prove that nothing they settled was left out:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/spec.py" trace --folder path/to/the/app
```

It names each answer and decision that no feature carries out. Give it a real place, and never point at a feature that doesn't do it.

Last, look at the choices that you made by yourself, like where it runs. Put the ID of each one in `rests_on` at every feature that would change with it, make the page again, and see that each is on the list in `DECISIONS.md`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/decisions.py" defaults --folder path/to/the/app
```

It prints the list. If it exits with anything but 0, the spec rests on a choice that nobody was told about. Add the ones it names with `add-default`, as the `decide` skill says. Then show the person what you added and ask for the `decisions` yes again, because the last one doesn't cover it.

**Never edit SPEC.md.** Change `spec.json` and run the script again. If it says the page was changed by hand, ask what that change should mean before you delete anything.

Leave out passwords, keys and the names of private people. Everyone who can read the repo can read this, and it may be public one day. So leave out what you read in a private place of theirs too, like another repo, a mail or a document. If the plan can't do without such a fact, ask them before you write it down.

**If you can't run code here,** give them `spec.json` as a file to keep, and no `SPEC.md`. [The page on that](references/without-code.md) says what to check yourself, and how they choose the scope. It takes the place of parts 7 and 8.

## 6. Attack the draft

A draft always reads better to whoever wrote it. Attack it from three sides, as [the attack](references/attack.md) says: missing facts, security, and what trips up a newcomer. Fix each finding or list it in `gaps`, then make the page again. The slider's script refuses a draft that wasn't attacked.

## 7. Go on to the scope slider

Tell the person how many features there are and that it's wide on purpose. The sliders start at your picks, and for an app that's there already at what it does today. One button takes all your picks. This step needs no yes, because nothing gets built from it yet.

The slider's input comes from the same data, so don't write it yourself:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/spec.py" slider --folder path/to/the/app --out sheet.json
```

Put that file outside the app's folder. If a half-built app's code is somewhere else, add `--code path/to/the/code`.

Then add the forecast, so the page says how long each size may take and what it costs each month:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/forecast.py" add --folder path/to/the/app --sheet sheet.json
```

It goes by the epics they finished before, which it reads on their GitHub, and by the prices in [costs](../../references/costs.md). With fewer than three epics it gives no time, and says so on the page. If it exits with anything but 0, go on without a forecast. Never make up a number in its place.

Then use the `scope-slider` skill from its step 5, with this file as the sheet. In a chat where they choose without the page, `forecast.py show` prints the same as a table.

## 8. Save the choices

They paste back a brief that starts with `<!-- scope-slider-choices`. Save it to a file exactly as it came, and run this in place of that skill's step 7:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scope.py" apply --folder path/to/the/app --brief brief.md
```

**If it's too long to write down word for word,** like a paste that reached you as a message and not as a file, save only its second line, from `<!-- choices` to `-->`. It holds every size and every note, so nothing else has to be copied. Then read the rest of their message for anything they added themselves.

`SPEC.md` then holds only the sizes they chose, with the rest under "Not in this version", and `SCOPE.md` lists the choices. If it exits with anything but 0, nothing was saved: tell them what it says.

Read them everything it prints. A size that nobody touched is your pick, or what the app does today, and not their choice, so name those when you ask for the yes. Name each thing that would leave the app too: someone may be using it. When a cut breaks something they keep, ask which of the two ways out they want, and run `scope.py change` with it.

A note of theirs can ask for more or less than a size holds. Settle each one before you go on: put what it asks for in a size of that feature in `spec.json`, or decide with them that nothing changes, and say which it was:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scope.py" settle --folder path/to/the/app --feature ID --how "You also get a mail when someone cancels."
```

Every other choice stays. Leave `--feature` out for the note below the sliders, and add `--changed ID` for each other feature whose sizes changed.

**A note that asks for something new** gets a feature of its own, with five sizes like the others. Show them those in the chat and ask which one they want. They don't need the slider again:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scope.py" change --folder path/to/the/app --feature ID --size Lean
```

With several new ones, name them all in that one command, each with its `--size`. Then settle the note. Never set a size that they didn't choose.

**"Put it in the plan, but don't start until I say so"** puts a feature on hold, whether they wrote it in a note or say it in the chat:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scope.py" hold --folder path/to/the/app --feature ID --until "Until you say that the trial is over."
```

It stays in the plan with its size, and no issue is filed for it. An app that comes in two parts, like a trial first and the real thing later, works the same way: offer to put every feature of the second part on hold. When they give their word, run `go` with the same `--feature`. That changes the scope, so show it and ask for the yes again.

**Sizes they want to use again,** like a "weekend version", get a name. Another app of theirs then starts from them, where its features have the same IDs. This needs their GitHub:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/presets.py" save "weekend version" --folder path/to/the/app
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/presets.py" load "weekend version" --folder path/to/the/app
```

Load one only when they ask for it by name, which `list` shows. Read them what it prints, like after `apply`: a size can hold something else in this app, and the features that it skipped aren't in the plan.

Then show both pages and ask for the `scope` yes, the way the `start` skill says. If `packs.py ready` stopped in part 1, say in the same message that App Goblin builds nothing after this yes, and what they can do with the plan. Just before you write that message, run this. It gives you one idea to explain, and says how much:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/next_idea.py" scope --folder path/to/the/app
```

Where a size leaves something open, say what you'd do about it in the form of [these four parts](../../references/teaching.md). Nothing gets built before their yes.

## 9. Try what could sink the plan

After their yes and before a repo is set up, look for what the plan rests on and nobody has seen work, like a page that has to copy to the clipboard on their phone. [Trying it first](references/try-first.md) says how to find those, what counts as a pass and where the results go. Most web apps have nothing like that: then say so in a line, put it in `TRIES.md` and go on.
