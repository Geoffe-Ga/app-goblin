---
name: rescue-repair
description: Use after a rescue audit, to close a half-built app's leaks and then clean up its code.
---

# Rescue: repair

Close what the audit found, while people keep using the app. **Every change is small, and every change has a way back.**

Start only when the audit's list has the person's yes. If there's no list yet, use the `rescue-audit` skill first.

Read the message with their yes yourself, because it can leave numbers out. Keep what it covers:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" agree --folder path/to/the/waiting/folder --yes MESSAGE_ID --but 4
```

`--but` is a number that they left out. Give it once for each, or not at all. **A leak that isn't covered waits.** If they add one later, that message is only for that one: run `agree` again with the first yes, and without its number.

Work in a clone of the app's repo, on a branch, and never on the main branch or the live site.

## 1. Write down what the app does today

Nobody can tell that a repair broke something if nobody wrote down what worked. So this comes before the first change.

Take the plan from the audit and keep it in the waiting folder, because each later step needs it. Add two parts to it:

```json
{
  "data": "made up",
  "accounts": {"a member": {"X-Token": "ana"}, "another member": {"X-Token": "ben"}, "an admin": {"X-Token": "cleo"}},
  "tables": {"bookings": "GET /api/tables/bookings", "members": "GET /api/tables/members"},
  "start": {
    "run": ["python3", "server/main.py"],
    "settings": {"PORT": "{port}", "DATABASE_URL": "made-up"}
  },
  "visits": [
    {"a stranger": "GET /api/tables/classes"},
    {"a member": "POST /api/bookings {\"class_id\": 1}"},
    {"a member": "GET /api/tables/bookings"},
    {"an admin": "GET /api/tables/members"}
  ]
}
```

- **`start`** starts a copy on this computer. The command makes the tables and the made-up people anew each time, so write a small script when that takes more than one step. `{port}` stands for a free port. If the app always uses the same one, add `"port": 8000`.
- **`settings`** has a made-up value for every setting in the app's own settings file. The script stops when one is missing, because the copy would open the real thing with it.
- **`visits`** is what people do in the app, in their order. Ask the person for the three things that must never break, like booking a class, and read the code for the rest.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" record --app path/to/the/code --plan path/to/the/waiting/folder/plan.json --folder path/to/the/waiting/folder --backup path/to/the/waiting/folder/2026-12-24-kiln-club.zip
```

It proves the backup first, and then writes `tests/behavior` into the app: the visits, what each person got, and a script that repeats them with nothing but Python.

**A hole is never written down as right.** What the wrong people can open goes into `holes.json` in the waiting folder. Keep it out of the repo, like the list of leaks. When it says that nobody is written down for something, ask the person who needs it, and add those people to `visits`.

Before and after each change, ask whether the app still does the same:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" check --app path/to/the/code
```

If it ends with anything but 0, say what it printed and don't go on. Never change `behavior.json` to make a repair pass. When the person wants something to work differently, that's a change of its own, after the leaks.

**If the app can't run here,** because it only works inside its builder, say that nobody can check the repairs by themselves. Write the visits as a list for the person instead, and ask them to go through it after each change.

## 2. Check every change

The visits only help when something repeats them on every change. In a private repo that uses some of GitHub's free minutes, and each review uses some of the person's Claude plan. Show both notes and wait for their yes:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/cost_note.py" show github-checks
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/cost_note.py" show claude
```

Then add the checks and Claude's review on a branch like `rescue/checks`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" add-checks --app path/to/the/code --backup path/to/the/waiting/folder/2026-12-24-kiln-club.zip --app-name "Kiln Club" --install "npm ci" --also "npm test"
```

- **`--install`** is what a fresh computer needs before a copy can start. Give it once for each command.
- **`--also`** is a check that the app has already. Run it here first, and leave it out while it fails: write down that it does, and fix it after the leaks.
- **`--main-branch`** names the branch that people use, when the script asks for it.

**Nothing that's there is replaced.** The checks get a file of their own, with a number in its name when that one is taken. If the app has a reviewer already, it stays and the script says so.

### Prove that they run

Checks can look finished and never run. So plant one that has to fail, and see GitHub stop it:

1. Commit the checks, push the branch and open its pull request. Wait until its checks have passed.
2. Make a second branch from it, like `rescue/planted`, and run this there:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" plant --app path/to/the/code
```

3. Commit it, push it, and open a draft pull request called "Never merge: a check that has to fail". Wait until its checks are done.
4. Ask GitHub, with the whole commit of each branch:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" prove-checks OWNER/REPO --title "Goblin checks" --planted COMMIT --clean COMMIT
```

`--title` is the name that `add-checks` printed. It can have a number at the end.

5. Once it says that the gate runs, close the draft without merging it, and delete its branch.

If it ends with anything but 0, the app has no gate yet. Do what it says, and close no leak before it passes.

The person merges the first pull request themselves, because it changes what decides about every later one. Then use the `connect-reviewer` skill for the one step that only they can do.

## 3. Replace each key that leaked

Taking a key out of the code doesn't make it safe, because copies of it are out there. It needs a new key, and the order decides whether anyone notices: the new key first, then the website and the server, then the phone app, and only then the old key is turned off. The history comes last.

Start with the first key on the list, and ask what comes next:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" key 1 --app path/to/the/code --folder path/to/the/waiting/folder --yes MESSAGE_ID --backup path/to/the/waiting/folder/2026-12-24-kiln-club.zip
```

It says what to do, how to undo it and what follows. Do that one step, or ask the person to, and then run it again with `--done` and the step's name. It checks what it can: a key hasn't moved while the code still holds it, or while the app does something else than before.

- **The person makes, saves and turns off every key,** at the service it belongs to. Never ask for one, and never repeat one that you see.
- **`--phones`** when people have a phone app that isn't in this code, and **`--no-phones`** when there's a folder for one and it was never released. Ask, if you don't know.
- **`--unused`** when the person says that nothing uses the key any more. Then it needs no new one, as long as the code doesn't hold it any more. `--no-unused` takes that back.

What you say with these is remembered the next time, and so is `--misused` below.

If a command says that another one is writing its notes, try again. When it says so every time, a command was cut off halfway. Show the person that message, and delete the file it names only when no other repair is running.

**Turning the old key off can't be undone,** so it needs a yes of its own, and the yes to the list isn't it. When its turn comes, the script writes `OLD_KEY_1.md` in the waiting folder, which says who would be cut off. Show the person that page, with the number of old phone versions from the store, and ask its one question. When they say yes, keep that answer:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" record old-key --folder path/to/the/waiting/folder --message ANSWER_ID --from chat
```

Only then ask them to turn the key off at its service. Once it's off:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" key 1 --app path/to/the/code --folder path/to/the/waiting/folder --yes MESSAGE_ID --backup path/to/the/waiting/folder/2026-12-24-kiln-club.zip --done retire --message ANSWER_ID
```

Ask about one key at a time. An answer that said yes to something else doesn't count, and neither does one from before the page changed.

If they'd rather wait, wait. Say once that whoever has the old key can use it until then.

**When someone is misusing a key,** like charges that nobody knows, that key can't wait for the list, the backup or the new key. Add `--misused`, leave out `--yes` and `--backup`, and the order starts with turning it off. Recommend that, say what stops, and let them decide. Their yes is kept the same way as above. Once the key is off, the steps after it need the yes to the list and the backup again. If it turns out that nobody is misusing it, `--no-misused` puts the usual order back.

## 4. Close the other leaks, one at a time

Go down the list. Each leak gets one small change, one pull request and one way back.

1. **Start from the newest main branch,** on a branch of its own like `rescue/members-list`, and say which leak comes next:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" begin 2 --app path/to/the/code --folder path/to/the/waiting/folder --yes MESSAGE_ID --backup path/to/the/waiting/folder/2026-12-24-kiln-club.zip
```

2. **Read what it could break, and ask the person** when that touches something they know and you don't, like a helper who needs the list.
3. **Make that one change and commit it.** Clean up nothing else on the way, however much it needs it.
4. **Ask whether it's closed:**

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" finish 2 --app path/to/the/code --folder path/to/the/waiting/folder --yes MESSAGE_ID --plan path/to/the/waiting/folder/plan.json
```

It repeats the visits, runs the check that found the leak once more, and stops if a leak that the person left out is gone too. Then it adds the lock to the tests, so commit `tests/behavior` as well.

5. **Open the pull request,** with its text from `${CLAUDE_PLUGIN_ROOT}/templates/pull_request.md`. Take the way back from what the script printed. If anyone can read the repo, say what people will notice, and not where the hole was.
6. **After the merge, look at the live app** the way a visitor would: its front page and the thing that people use most. If something broke, undo it first and find out why afterwards.

A change that isn't only code, like a rule in the database, has a way back of its own. Write that before you make the change, and give it to `finish` with `--undo "..."`. Leaks that were found by reading the packages need no `--plan`.

If a leak turns out to need more than one small change, stop and tell the person what it takes. To set one aside and go on with another:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_repair.py" drop 2 --folder path/to/the/waiting/folder
```

## 5. Say what's done

Write the report as the last part of the audit's page on leaks shows, with the pull request that closed each number. A key counts as closed once the old one is turned off. Read the person what's still open, and what nobody checked.

Never call the app secure. Say what was closed, and that its checks run on every change from now on.

## 6. Clean up the code

With the leaks closed, the code can get easy to change, and the app still does what it did. That has a list and a yes of its own. [Clean up the code](references/refactor.md) says how.

## 7. Go on to new features

A new app starts with an idea and an interview. This one is there already, so what it does today is the starting point, and new features begin at the decision sheet.

In a clone with the main branch up to date, make a branch like `rescue/new-features`. Ask the person what they want to add or change, and keep it in their own words, the way part 1 of the `interview` skill shows. Put in one sentence of your own about what the app is. Don't ask its questions, because the app answers most of them:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rescue_refactor.py" join OWNER/REPO --app path/to/the/code --folder path/to/the/waiting/folder
```

It stops while a leak that the yes covers is open, or while the clean-up is halfway, and says which. The person can leave out the clean-up: then nothing was planned, and nothing holds this up.

Show them the lines that it prints, and say that the ones marked as a guess are yours. If one is wrong, correct it with `playback`, as that skill shows. Then put `docs/goblin/IDEA.md` in a pull request, which the person merges. After that, use the `start` skill, which names the decision step.

**What the app is built with, and where it runs, is settled.** Put a question about that on the sheet only if a new feature can't be built on it. Then say what moving would cost the people who use the app today.
