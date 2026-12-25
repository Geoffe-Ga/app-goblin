---
name: rescue-repair
description: Use after a rescue audit, to close the leaks of a half-built app without breaking it.
---

# Rescue: repair

Close what the audit found, while people keep using the app. **Every change is small, and every change has a way back.**

Start only when the audit's list has the person's yes. If there's no list yet, use the `rescue-audit` skill first.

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
