# Recommend, and leave the choice with them

People should be able to explain each choice a week later, even one they made against your advice. A pick alone doesn't give them that.

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

## They set how much you explain

| They say | The recommendation | "Which way are you leaning?" | The idea |
|---|---|---|---|
| "Teach me", or nothing yet | All four parts | Asked | One, in two or three sentences |
| "Brief me" | All four parts, a short sentence each | Asked | One, in a sentence |
| "Just build" | One line with your pick, the reason and the case against it, then a question | Not asked | None |

When they ask for one of these in chat, keep it. Their own words count too: "keep it short" is "Brief me", and "just get on with it" is "Just build". If it could be either, take "Brief me".

```bash
python3 "PLUGIN_FOLDER/scripts/depth.py" build --folder path/to/the/app
```

The choices are `teach`, `brief` and `build`. It counts from the next stop on. Tell them in a few words what you switched to, so that they can change it.

- **It's theirs to set.** Go by what they ask for, and never by how they write or what they get wrong. Never score, grade or test anyone, and never write down what they do or don't know.
- **Warnings stay in full at every depth.** So does the list of what a yes would allow, because they can't agree to something they haven't seen. Both go above the question. At "Just build" they come right under the line.

## When it's hard to undo, ask first

A choice is hard to undo when changing it next month would mean moving people's data, breaking something they rely on, paying twice or starting over.

| Choice | Ask first? | Why |
|---|---|---|
| Which database holds the bookings | Yes | Moving real people's data later is slow, and some can get lost |
| How people sign in | Yes | Everyone who has joined would have to start again |
| What the app stores about people | Yes | It can't be left out after it's collected |
| The web address people will share | Yes | Old links stop working |
| The color of a button | No | One line changes it |
| The order of a menu | No | It can change any day |

Before you name your pick, and with no hint of it, say which choice it is and ask:

> Which way are you leaning, and why? You can skip this one.

- **They lean one way:** start from their reason. If you agree, give the case against it all the same. If you don't, their reason belongs in the case against yours. Don't call an answer right or wrong.
- **They skip it:** "skip", "you choose", "I don't know" and an answer about something else all count. Take it the first time, go on to the four parts, and don't ask about that choice again. It isn't a yes to your pick, because they haven't seen it yet.
- **It's a warning:** say what you'd do at once, like for [sensitive data](../skills/interview/references/sensitive-data.md). Someone who hears a risk needs the way out of it too.
- **In the interview,** one question follows the other. So your pick and the best case against their choice come at the top of the next message, in two short sentences, as [the page on questions](../skills/interview/references/questions.md) says.
- **There are several at once,** as on a decision sheet: name them all in one question, before you send the sheet.

## The four parts

Use this form when more than one answer is sensible and the choice changes what gets built:

```markdown
**My pick:** Keep the bookings in Postgres.
**Why:** It lives apart from the app, so an update or a crash of the app can't wipe out a booking.
**The best case against it:** It's one more thing to run and pay for. One file on a disk of its own would hold a small salon's bookings for years.
**What would change my mind:** You'd rather look after that file's backups yourself than pay a few dollars a month.
```

- **My pick:** one option, in words they'd use.
- **Why:** the one reason that matters most for their app. "Most people use it" isn't about their app. If it's just as true of the next best option, it isn't the reason.
- **The best case against it:** what someone who'd choose differently would say, at its strongest. Name what this app would lose. If you can't think of anything, look at the other options again.
- **What would change my mind:** a fact about their app that would flip the pick, and that they can tell you.

Then ask one question, and wait.

For a small choice that's easy to change, like a button's color, make it and say so in a line.

## Check it before you send it

Skip this at "Just build", because one line has no parts to check. Otherwise write the draft to a file in a temporary folder. If they write in another language, check it with the four names in English, and then say it in theirs.

```bash
python3 "PLUGIN_FOLDER/scripts/check_recommendation.py" draft.md
```

If it exits with anything but 0, add what it names. It can tell that a part is missing, and not whether it's any good. That's yours to judge.

A decision sheet has its own places for this, so it needs no draft. The reason, and what would tip it, go in `recommendation_reason`. The case against goes in the `cons` of the option you recommend. Give it at least one, because the sheet's builder doesn't check for it.

## One idea at each stop

A stop is a step that waits for their yes. At each one, explain one idea that will still help them on their next app, unless they said "Just build":

```bash
python3 "PLUGIN_FOLDER/scripts/next_idea.py" scope --folder path/to/the/app
```

The stops have the same names as in `approvals.py`. The script says how much to explain, picks an idea they haven't had while building this app, and remembers it. So run it once at each stop, just before you write the message that asks for their yes. A question you ask before that, like which way they lean, gets no idea.

- **Tie it to their app.** An idea with nothing of theirs in it is a lecture.
- **Put it after what they need for their yes,** and before the question.
- **It's the first thing to go** when [the stop is full](#when-a-stop-has-too-much-to-say).
- **Never more than one.** If the script gives none, or can't run, go on without one.
- **Don't quiz them on it,** and don't ask whether they understood. If they ask for more, tell them more.

## When a stop has too much to say

It has to fit on a phone, in about ten short lines. What goes in, in this order:

1. **What their yes would allow, and any warning.** These stay whole, whatever else goes.
2. **What they need to choose:** your pick with its case against, or the lines to agree to.
3. **What it costs,** if this stop leads to a bill.
4. **One idea** to learn from.
5. **The question,** last.

When it's still too long, take things out from here: first the idea, then what they've heard before, then the detail behind your pick. Put the whole of it in a file, attach it, and say in a line what's in there. Never shorten a warning to make room, and never split one yes over two messages.

If a skill names something else to say at that stop, it goes under the second point.

## When they choose something else

It's their app. If their choice has a cost you haven't named, name it once. Then build it as well as you'd have built yours, and don't bring it up again unless you learn something new.

Turning your pick down isn't a yes to the rest of what you showed. Change that part, show it again, and ask about whatever is still open.

Write down what they chose and why, in their words, in the file that holds the choice, like DECISIONS.md or SCOPE.md. If they gave no reason, leave it out. Don't ask for one, and don't make one up.

## Explain each pull request

Start its text from `PLUGIN_FOLDER/templates/pull_request.md`. It has three parts: what changed for the person who uses the app, why, and how to undo it. Use words they'd use. The names of files and functions can go below, under a heading of their own.

"Revert this pull request" is enough when it's true. Say what a revert can't bring back, like data that was deleted or a message that was sent.

```bash
python3 "PLUGIN_FOLDER/scripts/check_pr_text.py" text.md
```

If it exits with anything but 0, add what it names before you open the pull request.
