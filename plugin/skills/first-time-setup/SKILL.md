---
name: first-time-setup
description: Use when someone has no GitHub account, repo or Claude GitHub App yet, or asks what they need to set up before building.
---

# First-time setup

Take someone from an email address to an app's repo that's ready to build in. One step at a time: prove a step, then name the next. Don't list the steps ahead. Seven at once is where newcomers stop.

## Before step one

Show what it costs and what a public repo lets people see, as [the page for that](references/costs.md) says. Then ask whether they want to go on, and wait. Do this even when the first steps are done already. If they ask what they need, that's the whole answer: a Claude plan, a free GitHub account and Claude's app on it, one at a time and with your help. Add that a later step, connecting the reviewer, takes a computer for a few minutes. Until that's done, they press **Merge** themselves.

## Find the step

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/setup_status.py"
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/setup_status.py" --repo OWNER/NAME
```

Use the second form as soon as there's a repo. It answers with what's `proven`, the one `step` that comes next, `why`, and what to do `next`. If it exits with anything but 0, pass on its reason and stop there. A GitHub that's down isn't a missing account.

If you can't run code here, say so. Planning works without any of this, so carry on with the plan, and do the setup in a chat that can run code.

## Do that step

Say the step in a sentence, with why it's needed. The first time a word like this comes up, say what it means: a **repo** is the app's folder on GitHub, with every version of it. A **pull request** is a change that waits beside the app until somebody lets it in. **Checks** are the tests that GitHub runs on each change. Then:

| Step | Whose it is | What to do |
|---|---|---|
| `Claude plan` | Theirs | Building needs Claude Pro or a higher plan. They choose it and pay for it. |
| `GitHub account` | Theirs | They make the account, then connect it to Claude. Use the first two sections of [the GitHub steps](references/github.md). |
| `Claude GitHub App` | Theirs | They install it and choose the repos. Use the section on the app in [the GitHub steps](references/github.md). |
| `Repo` | Yours, after a yes | See "Ask before you make the repo" below. |
| `First pull request` | You open it, they merge it | For a new app, the `repo-setup` skill opens it. Once it's open, ask for the merge as [the page on that](references/first-pull-request.md) says. |
| `Review token` | Theirs, with your help | Use the `connect-reviewer` skill. It leads to [the page on the token](references/token.md). |
| `Railway` | Later | Setup is finished. Say so, and carry on with the app. |

Wait for them, then run the script again. Move on only when the step is in `proven`. Their word that it's done isn't the check, because the usual slip is an app that was installed without the repo. Where the script still can't see it, say what it said and look at that step together.

In Duet the script can't list the apps, so it checks the Claude GitHub App through a repo. If they have none, do the `Repo` step as soon as they say the app is in, and run the script with the new repo. That checks both.

One thing can stay unproven: on a public repo the script may not be able to see the Claude GitHub App. It leaves the app out of `proven` and goes on, and your first pull request is what shows that it works. Say it that way.

In Duet, a session sees only the repos it was given. If you have a tool that adds a repo to this session, use it for theirs before you decide that a repo is out of reach.

## Ask before you make the repo

The accounts can come at any time. A new app's repo comes after its plan, so check that first. The message is the one where they said yes to the scope:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/spec.py" ready --folder path/to/the/app --message ID
```

If it exits with anything but 0, make no repo. Say what it says, and go back to planning. An app that already has a repo skips this check.

This is the setup stop, so it takes a yes in their own message. They've seen both notes from "Before step one". If you're not sure, show them now. Recommend who can read the repo, the way [the page on recommending](../../references/teaching.md) shows, and leave the choice with them.

For a new app, go on with step 2 of the `repo-setup` skill. It writes the page they say yes to, and that one yes covers making the repo and putting the starter app in it.

For an app that somebody already began building, write `docs/goblin/SETUP.md` yourself: the repo's name, who can read it, and that you'll make it. Show them that. Just before you write that message, get the one idea to explain with it:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/next_idea.py" setup --folder path/to/the/app
```

If it gives none or can't run, ask without one. Tie their yes to what they saw:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" ask setup --folder path/to/the/app --file SETUP.md
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" record setup --folder path/to/the/app --message ID --from chat
```

Run `ask` just before you show it, and `record` when they say yes. Then make the repo if you can here. If not, they make it at https://github.com/new.

## When the repo is ready

As soon as `Repo` is in `proven`, put the app on their list, so "how are my apps?" finds it. Adding it twice changes nothing.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/app_status.py" add OWNER/NAME
```

The first app makes a small private repo in their account for that list, `app-goblin-apps`. Say so and get a yes before you run it the first time. On a no, carry on without it.

For a new app, the `repo-setup` skill does the rest: the starter app, the first pull request, the reviewer and the lock on the main branch.

## What stays theirs

- **Accounts, terms, payments and installs.** Explain what they'll see and what to press. Don't press it for them, even if they ask.
- **Passwords and keys.** Never ask for one or take one in the chat.
- **Public or private.** Recommend, and go by what they say. Never make a repo public without their yes to that.
