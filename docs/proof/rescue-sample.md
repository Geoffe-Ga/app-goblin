# A rescue that nobody noticed

App Goblin says that it closes the leaks of a half-built app while people keep using it. This page is the first test of that, on the made-up pottery club in [tests/rescue/sample_app](../../tests/rescue/sample_app/README.md). A test repeats all of it on every change to App Goblin, so it can't go out of date without a red check:

```bash
python3 -m pytest --no-cov tests/rescue/test_whole_rescue.py
```

It was run on December 24, 2026, Pacific time.

## What happened

The club's app was live at one address. A script used it without a break: it looked at the timetable, listed one member's bookings, opened two members' own bookings, listed the members as an admin and reopened a class. After each round it checked that every key of the live version still opened something. Meanwhile the rescue went through its steps.

| Step | What changed in the live app | Failed visits |
|---|---|---|
| Back up, and prove the backup | Nothing | 0 |
| List what's exposed: 8 leaks | Nothing. A copy was tried, and not the live app | 0 |
| Write down what the app does, and check every change | A new version with the same code | 0 |
| 1. The payment key that every visitor got | The new key in the settings, a new version, then the old key turned off | 0 |
| 2. The list of members, open to anyone | A new version | 0 |
| 3. The private messages, open to anyone | A new version | 0 |
| 4. Canceling a class, open to every member | A new version | 0 |
| 5. Other people's bookings, open to every member | A new version | 0 |
| 6. The database password in the code | The same three moves as the payment key | 0 |
| 7. The mail key in the code | The same three moves | 0 |
| 8. A key in an old commit that nothing uses | Turned off | 0 |

Then the audit ran once more. The four doors were closed. The four old keys were still in old commits, and none of them opened anything. The report named what closed each of the eight numbers, and nothing was listed as open.

**The script would have noticed.** Two more tests do it wrong on purpose. Turning the payment key off before the website has moved fails its visits, and so does a repair that closes a door on everyone.

## What this doesn't show

- **A real app with real people.** The sample is small, and it was made by the people who wrote the repair. A real one comes later, with its owner's yes ([#264](https://github.com/Geoffe-Ga/app-goblin/issues/264)).
- **A real host.** The pretend one starts the new version, waits until it answers and then switches over. A host that takes the old version down first makes people wait, whatever App Goblin does.
- **Information that has to survive.** The sample starts with fresh made-up rows in each version. A repair that changes a real database needs a way back of its own, and the repair asks for one.
- **Phone apps.** The sample has none. The order for them is tested, and nobody has released one with it.
- **The checks on GitHub.** The planted check was stopped by the same commands on this computer, and by a pretend GitHub. No real repo has run them yet.
- **An agent that follows the skill.** A script ran the commands in the right order here, and wrote the fixes that a person or an agent would have to find.
