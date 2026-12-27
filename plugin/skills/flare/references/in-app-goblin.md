# Flare in App Goblin

App Goblin ships a script that files the report, finds the first one about the same thing and asks the person one question. Do steps 1 to 3 of the skill first, and then this page in place of steps 4 to 7. The person may never have read code, so talk about their app and not about files.

Work in a clone of the app with the newest main branch, because the script looks up every line of code that you name.

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

## Look for the first report

```bash
python3 "PLUGIN_FOLDER/scripts/flare.py" near OWNER/REPO --about "THEIR WORDS, AND OTHER WORDS FOR IT" --file page/save.js
```

It lists what could be the same thing, the closest first, from people, the plan and the scans. Read the ones that come close, in the way that `PLUGIN_FOLDER/references/outside-words.md` shows. An empty list means that nothing came close.

## Write the draft

Save it as JSON, outside the clone:

```json
{
  "said": "The save button does nothing on my phone",
  "kind": "bug",
  "priority": "P1",
  "hole": false,
  "title": "fix(notes): save a note on a phone",
  "goal": "A tap on Save keeps the note.",
  "code": [
    {
      "file": "page/save.js",
      "line": 3,
      "code": "button.addEventListener(\"mousedown\", save);"
    }
  ],
  "repeat": ["Open a note on a phone.", "Change a word and tap Save."],
  "expected": "The note is kept.",
  "actual": "Nothing happens, and the change is gone.",
  "done": ["A tap on Save keeps the note on a phone."],
  "lines": 5,
  "risks": [],
  "unsure": ["Nobody has tried it on a tablet."]
}
```

- **`said`** is their sentence, word for word. Leave out names and anything private if others can read the repo.
- **`kind`** is `bug` or `feature`. A feature has no `repeat`, `expected` or `actual`.
- **`hole`** is true when someone could use it to get in, to see other people's data or to run up a bill. When in doubt, it's true. In a public repo nothing gets filed then, and the script says what to do.
- **`code`** names whole lines the way they are now. In a bug, the line where it goes wrong comes first, because that's how the next report finds this one. A feature can leave it out.
- **`done`** says what somebody can check when it's finished.
- **`lines`** is about how many lines of code will change.
- **`risks`** lists every change to sign-in, permissions, payments, personal data, the database, secrets or packages, and everything that deletes data. Each one has `kinds`, `change`, `worst` and `undo`, in words about their app. The script names a kind that the code touches and the list doesn't.
- **`unsure`** holds what you assumed or couldn't check. If you couldn't make it happen yourself, say that first.
- **`related`** can hold the numbers of other issues, like one that someone outside wrote.

**Anything over 300 lines gets split.** Add `parts`, two to five of them, in the order they get built. Each has its own `title`, `goal`, `done`, `lines`, `risks` and `code`, and is useful by itself. Then the draft has no `risks` of its own. If five aren't enough, it's a new feature for the plan and not a report.

## File it

```bash
python3 "PLUGIN_FOLDER/scripts/flare.py" file OWNER/REPO --folder PATH_TO_CLONE --draft FILE
```

If one that you read says the same in other words, put the report under that one instead:

```bash
python3 "PLUGIN_FOLDER/scripts/flare.py" again OWNER/REPO NUMBER --folder PATH_TO_CLONE --draft FILE
```

Both can run twice without doing anything twice. If the script stops, fix everything that it names and run it again. Never leave a risk out to get past it.

- **`filed`** has the new issues.
- **`first`** is the issue that was there already. The report is a note under it now.
- **`before`** has closed issues about the same line. Tell the person that it came up before.

## Ask one question

Tell them in a sentence what you found, with the address of the issue. Then pass on `say` from `ask` as it is, with nothing added and no second question. It names what could go wrong first, because "Build it now" is their yes to that too.

If `ask` is empty, somebody or something else filed the first one. Do what `do` says.

Until they answer, the issue has the label `blocked`, and nobody builds it. If time went by since you showed it, get the question again, because the words may have changed:

```bash
python3 "PLUGIN_FOLDER/scripts/flare.py" ask OWNER/REPO NUMBER
```

## Keep the answer

Only their own message in chat counts. `VERSION` comes from `ask`, and `ID` is the message:

```bash
python3 "PLUGIN_FOLDER/scripts/flare.py" answer OWNER/REPO NUMBER now --version VERSION --message ID --from chat
```

Write `backlog` in place of `now` if that's what they said. Then do what `do` says.

**Now** means that you build it next, with the `drain-lane` skill, and tell them when it's merged. Give that skill the same `ID` for `--message`. If another thread is building something, tell it to take this issue before its next one. If you can't reach it, tell the person which one gets finished first.
