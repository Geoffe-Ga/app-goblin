---
name: go-live
description: Use when an app should go online, get a link or a new version, or launch.
---

# Go live

Put the app on a real address early, as a test version that only holds made-up data. Real people and their details wait for the launch.

Do this as soon as the first issue, the skeleton, is merged and the main branch is green. Don't start the second issue before the link works. An app that's online from the start never has a big, risky first day.

## 1. Give it what Railway needs

In a clone of the app's repo:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/deploy.py" prepare PATH_TO_REPO --app-name "APP NAME" --repo OWNER/REPO --server PACKAGE.MODULE:NAME
```

`--server` is where the Python server is, like `salon.server:app`. If the script names a gap, fix it and run it again. If a file is there and differs, show the person what would change, and add `--replace` only after their yes.

Then run the app's own checks and send the files in a pull request, like any other change.

Two of the files need care from now on:

- **`stage.py`** marks each page as a test version and turns sign-ups away until the launch. Give the address that signs people up a name on its list, like `/sign-up`. Where someone could get an account another way, like the answer from a "Sign in with" button, call its `is_launched` first and turn them away too. If an outside service handles sign-in, close sign-ups in its own settings as well.
- **`.railway/railway.ts`** holds the settings for people who use Railway's command line. Railway doesn't read it by itself. Don't add a `railway.json` or a `railway.toml`: Railway stops reading those on January 1, 2027.

Put nothing real in the app: no customer list, no copy of an old database, no real names.

## 2. Say what it costs, and wait

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/cost_note.py" show railway
```

Show them the note. Opening the account, choosing a plan, adding a card and paying are theirs, so never do one for them. Say that the link will be public: anyone who has it can open the test version.

Then ask, and wait for their yes in this chat:

> Should I put APP NAME on your Railway account as a test version, at a public address?

## 3. Put it on Railway

**If you have tools for Railway,** and they've said yes:

1. Look for a project with the app's name first. If there is one, ask whether it's the one to use.
2. Make a project with the app's name, and one service in it from the repo's main branch.
3. Set the service's health check path to `/health`, and its timeout to 120 seconds.
4. Deploy the newest commit, so that it starts with those settings.
5. Make a Railway address for the service.

Touch nothing else in their account.

**If you don't,** guide them, one step at a time:

1. On Railway, make a new project, choose **Deploy from GitHub repo**, and pick the app's repo.
2. Open the service's **Settings**. Set the **Healthcheck Path** to `/health`.
3. If there's a **Wait for CI** switch, turn it on. A version that fails its checks then never goes live.
4. Under **Networking**, press **Generate Domain**, and send you the address.

An app that needs a key or a password doesn't start without it. The person types those into the service's **Variables** on Railway. Never ask for one in chat.

## 4. Check it before you share it

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/deploy.py" live PATH_TO_REPO --address https://ADDRESS
```

It asks the live app for its health, looks for the mark on the front page and tries to sign up. If it stops, fix what it names and run it again. Say that the app is live only when it passes. Then send `docs/goblin/live.json` in a pull request.

## 5. Hand over the link

Give them the link and ask them to open it on their phone. Tell them:

- It's a test version, and everything in it is made up.
- They can show it to people, and nobody should type in anything real.
- Each merged change goes live there by itself.
