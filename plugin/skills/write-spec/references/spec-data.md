# The spec's data

This is a whole `spec.json`, for a small app. The script checks every part of it and lists all the problems at once.

```json
{
  "title": "Salon Calls",
  "summary": "A page where one salon's customers book a visit, so the phone rings less.",
  "facts": [
    {
      "question": "Can a small salon send text messages for free?",
      "answer": "No, each message costs money.",
      "source": "the message service's price page",
      "read": "2026-12-24"
    },
    {
      "question": "How many people call on a busy day?",
      "answer": "About 30."
    }
  ],
  "gaps": {
    "facts": [],
    "security": ["Anyone can fill the calendar with made-up visits."],
    "newcomer": []
  },
  "features": [
    {
      "id": "booking",
      "name": "Booking a visit",
      "origin": "asked",
      "quote": "people should be able to book without calling",
      "asks_for": "Lean",
      "pick": "Solid",
      "why": "Without a way to cancel, people call, and that's what they want to stop.",
      "needs": [
        {
          "feature": "staff-sign-in",
          "from": "Lean",
          "at_least": "Lean",
          "why": "The salon sets its free times there, and nobody else may."
        }
      ],
      "carries_out": ["A1", "A2", "A4", "A6"],
      "sizes": [
        {
          "adds": ["A form that sends the salon a request for a day and a time."],
          "done": ["A request from a phone reaches the salon."],
          "issues": 2,
          "risk": "Two people can ask for the same time."
        },
        {
          "adds": ["A customer picks from the times that are free."],
          "done": ["A time that was just taken can't be booked again."],
          "uses": ["database"],
          "issues": 4
        },
        {
          "adds": ["A customer can move or cancel a visit from a link."],
          "done": ["A canceled time is free again for the next person."],
          "issues": 7
        },
        {
          "adds": ["Each stylist has their own hours and days off."],
          "done": ["Nobody can book a stylist on a day off."],
          "issues": 10
        },
        {
          "adds": ["A waiting list, and visits that repeat every few weeks."],
          "done": ["The first person waiting is told when a time opens."],
          "issues": 15
        }
      ]
    },
    {
      "id": "staff-sign-in",
      "name": "Signing in for staff",
      "origin": "needed",
      "asks_for": "Lean",
      "pick": "Solid",
      "why": "A shared password stays with everyone who ever worked there.",
      "carries_out": ["A3", "A5", "database"],
      "sizes": [
        {
          "adds": [],
          "issues": 0,
          "risk": "Anyone with the address can read every customer's name and number."
        },
        {
          "adds": ["One shared sign-in for the salon."],
          "done": ["Without signing in, nobody sees a booking."],
          "issues": 2
        },
        {
          "adds": ["Each person signs in as themselves, and can reset a password."],
          "done": ["Someone who left can't sign in anymore."],
          "issues": 4
        },
        {
          "adds": ["The owner sees everything, and a stylist only their own visits."],
          "issues": 6
        },
        {
          "adds": ["A second step at sign-in, and a list of who opened what."],
          "issues": 9
        }
      ]
    }
  ]
}
```

- **`facts`** are what was looked up, as [research](research.md) says. One without a `source` and the day it was `read` is listed as not known yet, with its answer as a guess. The list may be empty.
- **`own_server`** is `false` for an app that runs without a server, like a page they open in Claude. The forecast then counts hosting only at a size that names `railway` or `database` in `uses`. Leave it out for an app that has one.
- **`gaps`** are what each of the three [attacks](attack.md) found and you didn't fix. An empty list means that side found nothing that's still open. Leave a side out until its attack has run.
- **`id`** is small letters, digits and hyphens. Keep it when the name changes, because choices are saved under it.
- **`origin`** is `asked`, `needed` or `added`. `asked` needs a `quote` with their exact words. Take the question along when the answer means nothing without it, like "What it must never do: show a customer's number to another customer".
- **`asks_for`** is the size where their ask lands, or the smallest one that works for a `needed` feature. Leave it out when the origin is `added`.
- **`pick`** is the size you'd build, and **`why`** is the reason in a sentence that would sway them.
- **`needs`** names each other feature that this one can't work without, or isn't safe without. `from` is the smallest size of this one that needs it. That's Skeletal when even the barest version can't do without it, and that size then has to hold something. `at_least` is the size of the other one that's enough, Lean or bigger. The slider warns when a cut breaks that. Its page says nothing at Skeletal, so there you hear it from `scope.py apply`. Leave it out if there's nothing.
- **`today`** is only for an app that's there already: the size the feature has now, and the files that show it, like `{"size": "Lean", "seen_in": ["server/main.py", "src/App.tsx:15"]}`. The paths start at the code's folder. Leave it out for a feature the app hasn't got.
- **`carries_out`** names the answers and decisions behind the feature: `A3` for an answer in IDEA.md, and the ID on the sheet for a decision. When two sheets use the same ID, put the sheet's in front, like `2026-12-25-salon/database`. Every one of them needs a feature. An `added` feature may have none.
- **`rests_on`** names the choices you made by yourself that this feature would change with, like `["hosting"]`: the ID that each has at the end of `DECISIONS.md`. The page then says (default: `hosting`). Leave it out if there's none.
- **`sizes`** are five, from Skeletal to Bloated.
- **`adds`** is what this size has that the one before hasn't. Only the first may be empty, for "not in the app".
- **`issues`** is the total up to this size, not only the new ones.
- **`done`** is what someone could check. The first size that adds anything needs one, and a later size can leave it out.
- **`risk`** is what a small size leaves open. Leave it out where there's nothing to say.
- **`uses`** names what this size needs, and the one before didn't, that costs money every month. That's `database` for anything the app has to remember, like what people save or who may sign in. With `own_server` at `false` it's also `railway`, at the first size that needs a server. The forecast adds its price from [the page on costs](../../../references/costs.md). Leave it out where there's nothing.
