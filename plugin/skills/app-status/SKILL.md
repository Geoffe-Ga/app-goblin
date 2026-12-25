---
name: app-status
description: >-
  Use when someone asks "how are my apps?", what's open, broken or waiting
  across apps, or wants a page of them, or to pause or start one. Do NOT use to
  carry on with one app (use start).
---

# App status

Tell the person how each of their apps is doing, in one line each. Go by what the script finds, not by what you remember.

## Ask the script

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/app_status.py" show
```

Open with the `summary`. Then pass on each `line` as it is, one bullet for each app, in the order you get them: first `apps`, where the ones that need the person come first, then `unreadable`. Don't add an app from memory, and don't round "no check has run" up to "fine".

Then, if something waits on the person, ask about the first one. To carry on with an app, use the `start` skill with its repo.

If `apps` and `unreadable` are both empty, say that there's no app on the list yet, and offer to add one.

## Show it as a page

When the person asks for a page or a dashboard, or wants to see their apps side by side:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dashboard.py" --page apps.html
```

It prints the text and draws the same on the page, with each app on its path.

1. **Always send the text,** as it was printed. Not every app can show a page, and the text holds every fact that's on it. Never send only a link.
2. If you have a tool that publishes a page, publish the file as it is, and add its link. The page names their private apps, so keep it private unless they ask to share it.
3. If you can't publish a page, leave out `--page`. The text is the whole answer. If the page wasn't written, the text still came, so send that and say why there's no page.

The page doesn't change by itself. It says when it was read, so make it again when they ask again.

## If something is out of reach

An app that can't be read is in `unreadable`, with the reason in `why`. If the list itself can't be read, the script stops with exit code 3. In Duet, a session sees only the repos it was given:

1. If you have a tool that adds a repo to this session, ask it for each repo that was named, with write access for `app-goblin-apps` and for any app you'll work on. Then run the script again.
2. If an app still can't be read, say so. Never call it quiet or fine, because it could be the one that needs help.
3. If it's the list itself and the person never set up an app, there's no list yet. Offer to add their first app.

For any other failure, pass on the reason. Don't guess a line.

## Take a yes for any app

When something waits on a yes, or the person answers one here, list what waits:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/app_status.py" waiting
```

1. Show each item in `waiting`: the app, the step, and what its `files` say at those exact addresses. They're the version the yes will cover. What's in `ask_again` changed after it was shown, so go back to that app and show it again first.
2. Wait for the person's own message in this chat.
3. Store it, with the `code` of the item they said yes to and their message's id. If you can't see an id, use the message's time.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/app_status.py" yes CODE --message ID --from chat
```

If another app waits too, the script stops and names both. Ask which one they mean. Add `--named` only when their message says which app or step it's for, and never because you're fairly sure. For a yes to several, run it once for each.

`--from` is where you read the yes. Name that place truthfully. Only the person's own message in chat counts.

If GitHub refuses the save because the main branch is protected, record the yes in a clone with `approvals.py`, and send it in a pull request.

## Pause an app, or start it again

Do this when the person asks for it, for the app they name.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/app_status.py" pause owner/name
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/app_status.py" start owner/name
```

A pause stops new work: no new issue is picked and no new step begins. What's already open stays open, and a pull request that's under way still gets finished. Tell them that. The pause is an open issue in the app's repo, so they can also end it on GitHub by closing that issue.

After `start`, use the `start` skill to carry on.

## Put an app on the list

Setting up an app's repo ends with this. A person can also ask for it by name.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/app_status.py" add owner/name
```

The list is one small file in a private repo, `app-goblin-apps`, in the person's own GitHub account. The first app makes that repo, so say so and get a yes before you run it the first time. If it was just made and can't be reached, add it to this session and run the same command again. Adding an app twice changes nothing.
