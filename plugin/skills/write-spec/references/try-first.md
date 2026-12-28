# Try it first

A plan can rest on something that nobody has seen work. Finding out takes minutes now. In the middle of the build it costs the issues that were built on it.

## What's worth a try

Go through the scope they said yes to, and what's marked as not known yet in `SPEC.md`. Something gets a try when all three are true:

- The plan, or a feature at the top of it, doesn't work without it.
- It depends on something you don't control: their phone, a browser, another company's service, the place where the app runs.
- No page or document settles it. Something you can look up isn't a try.

Three at most, the one that would change the most first. What the first issue of the build shows anyway needs none.

Nothing left on the list? Then `docs/goblin/TRIES.md` holds only this, so that no later chat looks again:

```markdown
# What we tried first

Nothing needed a try.
```

## Before you try

Write each one in `docs/goblin/TRIES.md`, in this form, and fill in the last line afterwards:

```markdown
# What we tried first

## Copying a text on their phone

- **Rests on it:** Booking a visit.
- **The try:** A page with one button that copies a made-up text. They press it on their phone and paste it into a message.
- **It passes when:** The pasted text is the same, line breaks included.
- **If it doesn't:** They select the text by hand, and the feature gets smaller.
- **Result:** Not tried yet.
```

Agree with yourself on what passes before you see the result. "It seems to work" isn't one.

- **Made-up data only.** Everyone who can read the repo can read this page later.
- **The smallest thing that answers the question.** Nobody builds on it, so throw it away. It isn't the start of the app.
- **What costs money, opens an account, needs a key or reaches other people waits for their yes** to that one try. Say what it costs or who gets it.
- **What only they can do,** like pressing a button on their own phone, goes in one message: what to open, what to press and what to tell you.

## Afterwards

Write the day and what happened after "Result", also when it failed.

- **It passed:** say so in a line, and go on.
- **It failed:** tell them what that means for their app, with your pick for what to do. A smaller size is `scope.py change`. Another way of doing it can be a decision, and then the spec has to follow. Either one changes the plan, so show it again and ask for the `scope` yes again.
- **Nobody can tell yet:** say so. They choose whether to go on without knowing.

A later chat reads `TRIES.md` and doesn't try the same thing twice. The file moves into the repo with the rest of the plan.

**If you can't run code here,** the tries that only they can do still work. Give them `TRIES.md` as a file to keep.
