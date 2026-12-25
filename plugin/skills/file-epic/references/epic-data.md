# The epic's data

This is a whole `epic.json`, for the salon app in the spec's example. It's cut short, because a real plan of that size has about 11 issues. The script checks every part and lists all the problems at once.

```json
{
  "epics": [
    {
      "id": "E1",
      "title": "Book a visit",
      "outcome": "A customer books a free time from a phone, and the salon sees it.",
      "issues": [
        {
          "id": "E1.1",
          "title": "feat(booking): send a made-up visit from the page to the server",
          "plain": "A button on the page saves one made-up visit, and shows it.",
          "risks": [],
          "builds": ["booking"],
          "files": ["server/main.py", "page/index.html"],
          "makes": ["server/bookings.py", "tests/test_bookings.py"],
          "role": "You're a senior Python engineer who also writes plain web pages.",
          "goal": "Pressing the button on the page saves one made-up visit on the server, and the page shows what was saved.",
          "context": "The repo has the empty server and page from the setup. `server/bookings.py` will hold every visit from now on.",
          "format": "- One small pull request that closes this issue\n- A failing test first, then the code that passes it",
          "examples": "`POST /bookings` answers with the visit it saved: `{\"day\": \"2027-03-01\", \"time\": \"10:00\"}`.",
          "limits": "- The visit is made up. Nobody can choose a time yet.\n- No sign-in yet. That's its own epic."
        },
        {
          "id": "E1.2",
          "title": "feat(booking): offer only the times that are free",
          "plain": "A customer sees the free times of a day and takes one.",
          "risks": [
            {
              "kinds": ["personal data", "database changes"],
              "change": "Starts to keep the name and phone number of everyone who books.",
              "worst": "a stranger reads who visits the salon and when.",
              "undo": "the list can be emptied, but what was read stays read."
            }
          ],
          "builds": ["booking"],
          "files": ["server/bookings.py", "page/index.html", "tests/test_bookings.py"],
          "role": "You're a senior Python engineer who also writes plain web pages.",
          "goal": "The page lists the free times of a day, and a time that was just taken can't be booked again.",
          "context": "The visits are in `server/bookings.py`. The salon's opening hours are in the decisions.",
          "format": "- One small pull request that closes this issue\n- A failing test first, then the code that passes it",
          "examples": "Two people ask for 10:00 on the same day. The first gets it. The second reads \"That time was just taken\" and sees the times that are left.",
          "limits": "- The check for a free time and the saving happen in one step, so two people can't both win."
        }
      ]
    },
    {
      "id": "E2",
      "title": "Sign in as staff",
      "outcome": "Only the salon's own people see who booked.",
      "issues": [
        {
          "id": "E2.1",
          "title": "feat(sign-in): keep the list of visits behind a sign-in",
          "plain": "Only someone who signed in as staff sees who booked.",
          "risks": [
            {
              "kinds": ["sign-in"],
              "change": "Decides who gets to see the visits.",
              "worst": "a mistake lets anyone in.",
              "undo": "yes, by going back to the version before it."
            }
          ],
          "builds": ["staff-sign-in"],
          "after": ["E1.2"],
          "files": ["server/main.py"],
          "makes": ["server/sign_in.py", "tests/test_sign_in.py"],
          "role": "You're a senior Python engineer who knows how sign-ins get broken.",
          "goal": "Someone who isn't signed in gets no visits from the server, and a made-up member of staff does.",
          "context": "`server/bookings.py` gives the list to anyone now. The way to sign in was settled in the decisions.",
          "format": "- One small pull request that closes this issue\n- A failing test first, then the code that passes it",
          "examples": "`GET /bookings` without a sign-in answers 401 and holds no names.",
          "limits": "- One made-up member of staff. Adding real people comes next.\n- No password or key in the code."
        }
      ]
    }
  ]
}
```

## An epic

- **`id`** is `E1`, `E2` and so on, and **`title`** is a few words.
- **`outcome`** is one sentence about what a person can do when the epic is finished.
- **`issues`** are in the order to build them. The first one is the epic's skeleton. All the others in the epic wait for it, and it waits for the first issue of the whole plan. You don't have to write that down.

## An issue

- **`id`** starts with its epic's: `E1.1`, `E1.2`. It stays with the issue for good, because it's how a second run knows what was filed. Give a new issue a number nobody has used, wherever it goes in the order. Never number the others again.
- **`plain`** is one sentence for the person: what they or their users could see or do afterwards. No code, no file names, nothing they'd have to look up.
- **`risks`** lists each risky change in it. It's empty when there's none. The kinds are `sign-in`, `permissions`, `payments`, `personal data`, `deleting data`, `database changes`, `secrets` and `new packages`. `change`, `worst` and `undo` are about their app, and not about code. "Deletes old bookings" works, and "runs a migration" doesn't.
- **`builds`** names the features it's for, by their IDs in `scope.json`. An issue that takes something out names its feature here too. An issue of a new look names its picks in `DESIGN.md`, like `design:home-layout` for the pick called "Home layout". Once one issue does, every pick that changes something needs one. A name like `refactor:server/main.py` comes from the clean-up of a rescued app. A script writes those issues, so leave them as they are.
- **`after`** names other issues that have to be merged first, if there are any. When one gets stuck, only what waits for it stops.
- **`files`** are the ones it reads or changes. Each has to be in the repo, or be made by an issue that this one waits for.
- **`makes`** are the new ones.
- **`role`, `goal`, `context`, `format`, `examples` and `limits`** are Markdown. Every file you name there as `code` is checked too, scripts included. So is every file in a block of commands, which is one marked `bash` or `sh`, or not marked at all. A file that a command writes goes in `makes`. Mark a sample with its own language, like `ts` or `text`, and nothing in it is looked up.

The script adds what it can look up: the epic, what has to be merged first, what the plan says about each feature and what was left out of this version, and the limits that every issue has. Don't write those yourself.
