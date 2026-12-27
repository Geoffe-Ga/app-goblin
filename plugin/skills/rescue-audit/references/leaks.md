# Find what's exposed, and ask for one yes

This lists each leak in plain words: what's exposed, what closing it could break today, and how to undo it. It closes nothing. Start once the backup is proved.

**Two things never happen here.** Nobody tries a key that was found, and nobody tries anything on the live site or the real database.

**Read the names of the tables on the map first.** Health or children's information, stored card numbers, and signs that someone already got in [end the audit](stop.md) before any of this.

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

## 1. Look at the keys and the packages

```bash
python3 "PLUGIN_FOLDER/scripts/rescue_audit.py" --app path/to/the/code --folder path/to/the/waiting/folder
```

It reads the code, the history and a built site, and asks npm and PyPI about the packages. Only the packages' names and versions leave this computer. If a package doesn't exist or is one slip away from a known name, settle that before you install anything in part 2, because installing it runs its code.

## 2. Run a copy here

Who can open what can only be seen by trying, so run a copy of the app on this computer.

- **Give it a database of its own,** empty, with the tables that the code sets up.
- **Put a made-up value in place of every key and address** in its settings. A copy with the real settings changes what real people have, and sends them real messages.
- **Add three made-up people:** two members and an admin. Give each member one of everything, so there's something to find.

If it can't run here, because it only works inside its builder or needs a service you can't stand in for, leave this part out. Read the rules in the code instead, tell the person what they say, and say that nobody tried them. The list says so too.

## 3. Write down what to try

Read the code for the requests that list a table, open one record or do an admin's job. Ask the person which tables anyone may read, like a timetable. Then write the plan in a temporary folder:

```json
{
  "data": "made up",
  "accounts": {
    "a member": {"X-Token": "ana"},
    "another member": {"X-Token": "ben"},
    "an admin": {"X-Token": "cleo"}
  },
  "tables": {"members": "GET /api/tables/members", "classes": "GET /api/tables/classes"},
  "public": ["classes"],
  "records": {"GET /api/bookings/2": "another member"},
  "admin": ["POST /api/classes/1/cancel"]
}
```

- **`data`** is a promise that nothing real is behind the copy. Check it before you write it.
- **`accounts`** holds the headers that sign each made-up person in, like a cookie. `everyone` holds the ones that each visitor's browser sends anyway.
- **`tables`** needs a request for every table on the map. One that's left out is listed as not checked.
- **`records`** says whose each one is, and **`admin`** what only an admin may do. Add a body in JSON after the path when a request needs one.

## 4. Make the list

```bash
python3 "PLUGIN_FOLDER/scripts/rescue_audit.py" --app path/to/the/code --folder path/to/the/waiting/folder --address http://localhost:8000 --plan path/to/plan.json
```

It refuses any address that isn't on this computer. The list is `docs/goblin/LEAKS.md` in the waiting folder. **Keep it out of the app's repo, out of issues and off every page,** because it tells people where the holes are. Stop the copy when you're done.

Read "Not settled" yourself first. Answer what the code can answer, fix the plan and run it again. What's left are questions for the person.

## 5. Ask for the yes

Pick the idea to explain, and take the fingerprint of the list just before you show it:

```bash
python3 "PLUGIN_FOLDER/scripts/next_idea.py" leaks --folder path/to/the/waiting/folder
python3 "PLUGIN_FOLDER/scripts/approvals.py" ask leaks --folder path/to/the/waiting/folder --file LEAKS.md
```

Show the whole list, with the first one said in a sentence of your own. Recommend what to do as [the page on recommending](../../../references/teaching.md) shows, and end on one question: "Should I close these, one at a time?"

- **They say yes:** record it, as the `start` skill shows, with the step `leaks`.
- **They leave some out,** like "all but 4": that message is the yes. Leave the list as it is, since the numbers count.
- **They ask, or want to wait:** answer, and close nothing. Waiting is theirs to choose. Say once what stays open in the meantime.

**Nothing is closed before that yes.** The one exception is a key that someone is misusing, which the skill's part on keys covers.

Then the `rescue-repair` skill closes them, one at a time and each with a way back.

## 6. Write the report

Write it once the leaks are closed, or when the person decides to stop. Name the pull request that closed each number on the list:

```bash
python3 "PLUGIN_FOLDER/scripts/rescue_report.py" write --folder path/to/the/waiting/folder --fixed 1=12 --fixed 2=13
```

It says what was checked, found, fixed and not checked, in that order, and saves `docs/goblin/RESCUE.md` in the waiting folder. If you change its words, check them:

```bash
python3 "PLUGIN_FOLDER/scripts/rescue_report.py" check path/to/the/waiting/folder/docs/goblin/RESCUE.md
```

**Never call the app secure or compliant,** in the report or in chat, and never say that it has no vulnerabilities. No check can show that. Read "Still open" and "Not checked" to the person, because those are what they still have to decide about. While something is still open, the report stays as private as the list.
