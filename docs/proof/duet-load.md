# Loading the plugin in Duet

The first test in [the spec](../goblin/SPEC.md#the-first-test-does-your-plugin-load-in-duet) asks whether Duet loads a plugin from a person's own GitHub repo. Everything else builds on that.

**It does.** On December 26, 2026, at 8:17 PM Pacific, version 0.2.0 was running in Duet, straight from this repo. The owner had added it on the plugins page of their Claude account. So [the directory listing](https://github.com/Geoffe-Ga/app-goblin/issues/26) doesn't have to come first.

## What was tried

| Where | What was tried | What happened |
|---|---|---|
| A new Duet chat | The start hook | `App Goblin 0.2.0 is installed. To use it, say "build me an app" or "where were we".` |
| | The `version` skill | `App Goblin 0.2.0` |
| | The list of skills | All of App Goblin's, each starting with `app-goblin:` |
| | `current_version` on the live server | `{"version": "0.2.0"}` |
| | `next_step` with nothing done yet | `Idea`, because there's no IDEA.md |
| | `next_step` with the plan done, issues open and a green main branch | `Build`, because issues are open |
| The owner's own chat | The `first-time-setup` skill | It showed the costs and what others can see, then waited for a yes |
| A Duet task that was already there | Picking it up again after the plugin was added | It had the plugin too: the skills were listed and `version` printed `App Goblin 0.2.0` |
| | `github.py`, on this repo | It read the repo |
| | The live server | No connection. That task's network settings didn't allow the address |

The session that made the calls in the new chat reported those rows. The rows about the task come from the task that wrote this page. The owner's row is from what they pasted.

## How long an update takes

Version 0.2.1 merged on December 26, 2026, at 10:39:37 PM Pacific. Nobody was asked to press anything for it.

| When | Where | What it had |
|---|---|---|
| 10:40:03 PM | A Duet session started after the merge | Its copy of the plugin was put in place |
| 10:40:13 PM | The same new session | `App Goblin 0.2.1`, and a start line that said the same |
| 10:40:34 PM | A Duet task that was open since before the merge | Still 0.2.0 |

**So a new session had it 26 seconds after the merge, and maybe it was ready sooner.** That's one session, once, in Duet. A task that's already open can keep the older version, so start a new one after a release. The new session was started by another session, which reported the first two rows.

## What it brought to light

- **A Duet task may not reach the server.** Its network lets through only some addresses. Nothing broke, because no skill calls the server.
- **The server's tools have two possible names.** Where the account is already connected to the same address, Duet uses that connection, and the tools start with `mcp__app-goblin__` rather than `mcp__plugin_app-goblin_app-goblin__`. No skill uses either name.
- **Duet rewrites the top of some skill files.** In 26 of the 34 skills, the settings at the top came out in another layout. They mean the same, and the instructions below them match this repo exactly. But a check that compares whole files with [the lock file](../../plugin/skills.lock.json) would call an installed copy changed, so it has to run in the repo.

## The same thing in Claude Code

This was tried on December 26, 2026, in a clean copy of Claude Code 2.1.358. It wasn't signed in, so no Claude took part.

| Step | What happened |
|---|---|
| Add the repo and install | Version 0.2.0 and its 34 skills loaded, and the start line came up |
| Update from 0.1.0, using a local copy of the repo | It moved to 0.2.0, and the next session's start line said so |
| Remove the plugin and the marketplace | The next session loaded none of its skills or hooks, and nothing of it was running. Its files stayed in Claude Code's cache folder |

## What's still to be seen

- **What's left after removing it from a Claude account.** Nobody has removed it yet.
- **The rest of the first test.** It also wants a trial repo where a Duet task files and merges. That's [#170](https://github.com/Geoffe-Ga/app-goblin/issues/170) and the issues after it, where App Goblin builds its first app.

[#47](https://github.com/Geoffe-Ga/app-goblin/issues/47) stays open for the removal.
