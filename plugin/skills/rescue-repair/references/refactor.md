# Clean up the code

The app does the same as before, and its code gets easy to change. That's worth doing when new things will be built on it. If the person only wants the app to keep running, say that this can wait.

Start when these two are true:

- **Every leak that the yes covers is closed.** Moving code around an open hole can make it bigger, or hide it.
- **The checks run on every change,** and `prove-checks` said so. If the app can't run here, stop: nothing would notice a mistake.

Work in a clone of the app's repo, with its main branch up to date.

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

## 1. Look at what's tangled

```bash
python3 "PLUGIN_FOLDER/scripts/rescue_refactor.py" rank --app path/to/the/code
```

It only reads. Tell the person in two or three sentences which file helps most, and what that means for them, like "every change to bookings goes through one function that's hard to follow". Leave out the points, unless they ask. If nothing is tangled, say that and go on to new features.

## 2. Make the list

On a branch like `rescue/clean-up`:

```bash
python3 "PLUGIN_FOLDER/scripts/rescue_refactor.py" plan --app path/to/the/code
```

It writes small issues into `docs/goblin`, the worst function first. To find out which visits protect a function, it breaks that function in a copy of the app and looks who notices. Where nobody does, an issue that adds a test comes first.

If it exits with anything but 0, say what it printed and settle that first. Never edit the pages or `epic.json`. Before the yes, you can run it again, and it makes a new list.

Read one issue from the middle as if you knew nothing else. Would you know what to do, and when it's done?

## 3. Ask for one yes

```bash
python3 "PLUGIN_FOLDER/scripts/rescue_refactor.py" show --app path/to/the/code
```

```bash
python3 "PLUGIN_FOLDER/scripts/next_idea.py" refactor --folder path/to/the/code
```

Show them the whole list, word for word, with the risky changes first. Then the idea, and then one question. Say that visitors shouldn't notice anything, and that this is what the tests are for. Give the case against it too, as [the page on recommending](../../../references/teaching.md) shows: it takes time and part of their plan, and brings nothing new that they can see.

When they say yes, keep that one message for both, because the merge gate looks for the yes to an epic:

```bash
python3 "PLUGIN_FOLDER/scripts/approvals.py" record refactor --folder path/to/the/code --message MESSAGE_ID --from chat
python3 "PLUGIN_FOLDER/scripts/approvals.py" record epic --folder path/to/the/code --message MESSAGE_ID --from chat
```

## 4. File it

Put all of `docs/goblin` in one pull request, with `state.json`. The person merges this one themselves, because it holds their yes. Then:

```bash
python3 "PLUGIN_FOLDER/scripts/rescue_refactor.py" file OWNER/REPO --app path/to/the/code --message MESSAGE_ID
```

You can run it as often as you like. Nothing is filed twice.

## 5. Build it, one issue at a time

Use the `drain-lane` skill with the number of this epic. All of it holds here, with one more rule:

**A test of what the app does today may be added, and never changed or taken out.** A clean-up that needs another test did more than clean up. The merge gate stops at a visit that was changed or taken out, too. It sees only the record of the visits, and this also runs them. So run it before every push, and once more before every merge:

```bash
python3 "PLUGIN_FOLDER/scripts/rescue_refactor.py" check --app path/to/the/code
```

It compares your branch with the main one, and makes every visit again.

- **0:** go on.
- **1:** the app does something else than before, or something couldn't be read. Fix your change, and never the test.
- **4:** your change edits a test. If that was a mistake, put the test back. If the clean-up can't do without it, **don't merge, and don't ask the merge gate:** it doesn't know this rule. Put the pull request aside the way that skill's part "ask" says. Tell the person what the app did, what it would do now, and who would notice. Only their yes to that one change lets it through.

### Add a visit before you move something

The visits often miss a part of a function, like what it says when a booking is full. Add one for it before you touch the code, because it has to be written down while the app still does the old thing. Put it in the plan's `visits` and run `record`, as part 1 of [the repair](../SKILL.md) shows. When it says that something is a hole, stop. That's a leak that nobody found yet, and it goes on the list of leaks.

### When the number can't be reached

Each issue says how many ways through a function may be left. `rank` counts them. If the last few would only come off by hiding the same tangle in more places, stop where the code is clearest. Say so in the pull request, with the number you reached.

If you find a bug, file an issue for it and leave it as it is. Somebody may count on what the app does today, and a fix is a change that visitors notice.

## 6. When every issue is closed

With the main branch up to date again, compare the app with how it was before:

```bash
python3 "PLUGIN_FOLDER/scripts/rescue_refactor.py" report --app path/to/the/code
```

Give the person the paragraph, and the numbers if they want them. **If a number got worse, say which one and why, in the same message.** More lines can be fair, because small functions take more room. A function that got harder isn't: say what you'd do about it. If this clean-up isn't the newest one in the plan, name it with `--epic`.

If `plan` said that more functions wait, start again at part 1 with a list and a yes of its own. Ask first whether that's worth it to them. Otherwise go on with [new features](../SKILL.md#7-go-on-to-new-features).
