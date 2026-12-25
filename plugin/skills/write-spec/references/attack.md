# Attack the draft from three sides

Each side is a separate pass that only looks for what's wrong. It doesn't praise, and it doesn't rewrite.

**With helpers** (a tool that starts another agent), start all three side by side. A helper sees nothing of this chat. Give it IDEA.md, DECISIONS.md, SPEC.md and one part below, and say: "Find what's wrong with this plan from this one side. Send back each finding with the feature it belongs to, what happens to a person because of it, and the smallest fix. Only read. Send back nothing you can't tie to a line or a missing line."

**Without helpers,** make the three passes yourself, one at a time. Finish and write down one before you start the next.

## Missing facts

- What does the plan take for granted about a price, a limit, a law or another service, with nothing under "What was looked up"?
- Which answer or decision does no feature carry out? Do two features disagree with each other or with a decision?
- What happens at the edges: nothing there yet, a thousand of them, two people at once, no connection, another time zone?
- What does the person have to do or pay every month to keep it running?

## Security

- Follow each kind of data from the moment someone types it. Who can see it, change it and get it out? How does it get deleted, and when?
- Can people leave? Look for a way to delete an account and everything tied to it, and to get a copy first.
- For each page and each action: what happens when a stranger, a former helper or the wrong customer opens it?
- What can someone do a thousand times: send, sign up, guess a password, run up a bill?
- What happens after a mistake: a backup, a way to undo, a way to find out?
- Health, children, money or identity: does the plan keep more than it needs?

## What trips up a newcomer

Read it as someone who has never built an app.

- Which word would they have to look up? Say the plain one, or explain it where it stands.
- Which size can't they picture? They have to choose between them, so each one has to say what someone sees or does.
- Which risk doesn't say what happens to whom?
- What will surprise them later: an account to open, a card to give, a wait, a bill?

## Then, for each finding

1. **Fix it** in `spec.json` when the fix is clear: a new feature, a line in a size, a risk or a fact. Most findings end here.
2. **Look it up** when it's a missing fact, as [research](research.md) says. One that can't be found belongs in `facts` and not in `gaps` too.
3. **List it** in `gaps`, under its side, when it stays open. Write it for the person: what could happen, in a sentence that names the part of the app. They see it beside the sliders.
4. **Drop it** only when the plan already covers it. Say where.

A hole that lets a stranger read or change people's data gets fixed and never only listed.

Give a side an empty list when nothing of it is left open. One round is enough, unless a fix added a feature: then look at that one from all three sides too.
