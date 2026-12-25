---
name: side-by-side
description: Use when people using a live app should settle a design choice, or to read or stop such a test.
---

# Side by side

Show half of the people who use a live app another version of one page, and count which one gets more of them to do its main job. Nobody sees anything new before the person's yes, and only totals are kept.

## 1. See whether a test can answer it

A test needs a lot of people, so most choices are better made by eye with the `decide-design` skill. Go on only if all of these are true:

- **The app is open to real people.** The script refuses before the launch.
- **It's one change on one page,** like where a button is. With two changes at once, nobody can tell which one did it.
- **The app's own server hears about it** when someone does the main job, like a booking that's sent.
- **Nobody is worse off with either version.** Never test a price, a warning, what people agree to, or how to cancel or get help.
- **The app isn't for children.**

Find out how many people open that page in a week, and how many in 100 of them do the job now. Look at what the app has saved. If nobody knows, say so and ask the person for a guess. Then ask which rise would be worth the change.

## 2. Build the second version

It goes live hidden, through a pull request like any other change. The page's `<html>` tag will say which version a person gets:

```css
[data-side-by-side="b"] .book {
  order: -1;
}
```

A script on the page can read `document.documentElement.dataset.sideBySide`. Version "a" is the page as it is today, so change nothing for it. To look at "b" yourself, add the attribute to the tag in your browser. It has to pass the same checks for contrast and touch as any other page.

## 3. Ask for the yes

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/side_by_side.py" plan --folder PATH_TO_REPO --name big-button --page / --today "WHAT IT LOOKS LIKE NOW" --new "WHAT THE OTHER HALF GETS" --goal "book a visit" --counts "POST /bookings" --now 10 --hoped 15 --a-week 300
```

`--counts` is the request as the server sees it, so look it up in the server's own code. If it's put behind a prefix like `/api`, the prefix belongs in it. `--now` and `--hoped` are people in 100. Leave out `--a-week` if nobody knows it. The script works out how many people the test needs, and writes `docs/goblin/SIDE_BY_SIDE.md`. If that takes more than twelve weeks, say so and suggest a bolder change or a choice by eye.

Just before you show the page:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" ask side-by-side --folder PATH_TO_REPO
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/next_idea.py" side-by-side --folder PATH_TO_REPO
```

Show the whole page, and explain the idea if there is one, as [the page on recommending](../../references/teaching.md) says. Then ask:

> Should I show the new version to half of the people who open that page?

When they say yes in this chat, keep it:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" record side-by-side --folder PATH_TO_REPO --message ID --from chat
```

## 4. Start it

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/side_by_side.py" start --folder PATH_TO_REPO --message ID --date TODAY
```

It adds the code that picks a version and counts, with its own tests. Put the sentence about the cookie on the app's privacy page in the same pull request. When it's merged, follow the deploy with the `go-live` skill, then open the page in a private window a few times until you've seen both versions.

Don't change that page while the test runs, and never look for a winner early.

## 5. Read it

The numbers are in the app's log, and Railway throws old logs away after a few days, 7 on its Hobby plan. So once a week, save the log since the last time to a file. With tools for Railway, get it yourself. Without them, ask the person to open the service, then its newest deployment, then its logs, and to share them. Then run:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/side_by_side.py" read --folder PATH_TO_REPO --log FILE --date TODAY
```

It adds the numbers to `docs/goblin/side-by-side.json`. Reading the same log twice counts nobody twice. Send that file in a pull request.

- **"Can't tell yet":** pass that on, and how many people it still needs. Don't work out who's ahead yourself, not even when they ask. Say that you'd be guessing, and that the plan settled the number so that luck can't pick.
- **"Don't go by this test":** stop it and look for the mistake in the app.
- **An answer:** give all of it, with what it doesn't show. Then say what you'd do and leave the choice with them. The better number isn't an order: they may like the other one more, or have a reason that no count can see.

## 6. Stop it

Stop as soon as there's an answer. The person can also stop any day, for any reason, and so can you when the app breaks for one of the two halves.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/side_by_side.py" stop --folder PATH_TO_REPO --date TODAY
```

Everyone then gets today's version again. If the new one stays, make it the only one in the same pull request, by taking `[data-side-by-side="b"]` off its styles.
