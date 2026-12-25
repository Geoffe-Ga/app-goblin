# Deciding without code

For a chat where you can't run code, so there's no page to build. Everything else in the skill holds: the choices that matter, honest trade-offs, a pick you'd stand behind.

## 1. Lay the choices out

Write the sheet's JSON first, as step 3 and [the schema](schema.md) say, and give it to the user as a file named `<id>.json`. It holds the whole case for each option, and a session that can run code builds the page from it.

Then put the choices in the chat, in the sheet's order. Many people read this on a phone, so send three at most in one message, and wait for the answers before the next three. Give each one:

```markdown
**1. How neighbors sign in.** The page shows phone numbers, so strangers can't see it.

- **a. A link by email** (my pick): no password to forget. About 2 days.
- **b. One code for the street:** everyone shares it. Half a day, and someone who moves away still knows it.

I'd take a, because you can take someone off the list. If you'd rather not collect email addresses, b wins.
```

- Say in a sentence what's decided and why now.
- Give each option its best point, its worst point and what it costs.
- Give your pick, the honest reason, and what would tip it.
- Name a risk that could hurt someone, even when it makes the message longer.

End with how to answer: "Reply like *1a, 2 your pick, 3 later*, and add anything you want me to know." If an answer fits two options, ask. Don't guess, and don't take silence for a yes.

If you made small choices by yourself, list them in the last of these messages, with why and how to change each.

## 2. Write the answers down

Play the answers back in a short list. Then write them in this form, which is the one the page copies. Name the file `DECISIONS.md` in an App Goblin app (it has an `IDEA.md`), and `<id>-answers.md` anywhere else. Give it to them to keep.

````markdown
<!-- decide-answers sheet=2026-12-24-shelf -->
# Decisions: Tool shelf

1. **How neighbors sign in** (`sign-in`): A link by email
   - Notes: Send the link again if they lose it.
2. **Deposits** (`deposits`): Ask me later (No deposits for now)
3. **How long a loan lasts** (`loans`): Other: until the owner asks

```json
{
  "sheet": "2026-12-24-shelf",
  "answers": [
    {"id": "sign-in", "status": "decided", "choice": ["link"], "other": "", "notes": "Send the link again if they lose it."},
    {"id": "deposits", "status": "deferred", "choice": ["__defer"], "for_now": ["none"], "other": "", "notes": ""},
    {"id": "loans", "status": "decided", "choice": ["__other"], "other": "until the owner asks", "notes": ""}
  ]
}
```

## Small choices I made

- Where it runs: Railway, because it runs the app and its database in one place. To change it, say where. It takes about a day before launch.

## What they said about the whole project

- Only people on our street should see phone numbers.
````

A script can read this later, and it stops at anything that differs. So:

- The sheet's ID, and each decision's and option's ID and label, are exactly the ones in the JSON file.
- Every decision is in the list and in the data, in the sheet's order.
- `decided` has the options they chose. An answer of their own is `__other`, with their words in `other`.
- `deferred` is for "later". `for_now` holds your pick. Ask again before the first work that depends on it.
- `open` is for one they skipped. Its `choice` is empty, and the list says `no answer`.
- `notes` holds what they said beside a choice, in their words. In the list, a line break in a note is ` / `.
- A remark that belongs to no single decision goes in the last part, in their words. Don't put it beside the nearest choice, where it would read as a condition on that one. It binds all the work, so tell them where it changes something.
- Leave out either of the last two parts if it would be empty.

Then go on from the list in step 6, without its scripts.

## 3. Back in a session that can run code

- **In an App Goblin app,** use the `start` skill. It takes both files over.
- **Anywhere else,** save the sheet where step 3 says, and read the answers the way step 6 does.

Either way, nobody has to choose again.
