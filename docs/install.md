# Add App Goblin

App Goblin is a plugin for Claude. You add it to your account once, and Claude can then walk you from an idea to a live, tested app. It's free. The building uses your Claude plan's limits.

## Where it works

| Where | Who can use it | What you get |
|---|---|---|
| **Claude Duet** | Pro, Max, Ultra and Team plans. Not where your plan is billed in the UK, Switzerland or the EEA | Everything. App Goblin is made for Duet first |
| **Claude Code** | Anyone who can use Claude Code | Everything that a session on your own computer can do |
| **Claude chat** | Anyone who can add a plugin | Planning, up to a scoped plan. Building moves to one of the other two |

On a Team plan, someone who runs the organization has to turn on Duet. The same person decides whether you can add plugins of your own.

[Who can use Duet](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet) can change. This was read on December 26, 2026.

## Add it to your Claude account

This covers Duet, Claude chat, and Claude Code when you're signed in to the same account.

1. In a browser, open [the plugins page](https://claude.ai/customize/plugins), signed in to the account you use for Duet.
2. Choose **Add**, then **Add marketplace**. A marketplace is a list of plugins, and this repo is one with a single plugin in it.
3. Enter `Geoffe-Ga/app-goblin`.
4. Select **App Goblin**, then **Add**.
5. If you see **Sync automatically** for the marketplace, turn it on. New versions then reach you without another step.

Look under **Connectors** on the plugin's page too. App Goblin's small server is listed there. Connecting it is optional, because every skill works without it. [The privacy page](privacy.md) says what it keeps.

Anthropic doesn't check a plugin that you add this way, so add only the ones you trust. App Goblin's code is all in this repo.

## Check that it works

Start a **new** chat or task, because one that's already open may not have the plugin yet. Then ask:

> Which version of App Goblin do I have?

You should see `App Goblin` and a number, like `App Goblin 0.2.1`. If you do, say **"build me an app"**.

If Claude doesn't know App Goblin:

- Check that you're signed in to the account you added it to.
- Open [your plugins](https://claude.ai/customize/plugins/yours) and see whether App Goblin is there and turned on.
- Start another new chat or task.

If Claude answers with an older skill of the same name, [turn off older copies](old-skills.md).

## Add it only in Claude Code

Use this if you don't want it on your account. You need `git` and Python 3.11 or newer. In a terminal:

```bash
claude plugin marketplace add Geoffe-Ga/app-goblin
claude plugin install app-goblin@app-goblin
```

Then start Claude Code. In a session that's already open, run `/reload-plugins`.

Don't do both. If you've added App Goblin to your account, Claude Code gets that copy the next time it starts.

## Get a new version

**On your account,** with **Sync automatically** on, there's nothing to do. Without it, choose **Check for updates** for the marketplace on the plugins page. Either way, start a new chat or task to use it, because one that's open can keep the older version. The first time we timed it, in Duet, a new version arrived [in under a minute](proof/duet-load.md#how-long-an-update-takes).

**In Claude Code,** if you added it there:

```bash
claude plugin marketplace update app-goblin
claude plugin update app-goblin@app-goblin
```

Then start Claude Code again. [The changelog](../CHANGELOG.md) says what's new.

## Remove it

**From your account:**

1. On [the plugins page](https://claude.ai/customize/plugins), choose **Add**, then **Manage marketplaces**.
2. Open the menu beside the app-goblin marketplace, and select **Remove**. App Goblin goes with it.

**From Claude Code,** if you added it there:

```bash
claude plugin uninstall app-goblin@app-goblin
claude plugin marketplace remove app-goblin
```

New chats, tasks and sessions then start without it. Your apps stay as they are, because their code and plans are in your own GitHub repos. That includes any scans or reviews App Goblin set up there. They run on GitHub, so turn them off in the app's repo if you don't want them.

## What was tried

- **Adding it to an account and using it in Duet:** done by the owner on December 26, 2026. [What happened](proof/duet-load.md).
- **Every terminal command on this page:** run as written on December 26, 2026, with Claude Code 2.1.358.
- **Not tried yet:** removing it from an account, Claude chat outside Duet, `/reload-plugins`, and Windows, where the scripts need a `python3` command. The steps for an account, and the names of the buttons, come from [Claude's own help pages](https://claude.com/docs/plugins/overview).
