# Ready for Claude's directory?

Claude's directory is where people find plugins and connectors inside Claude. App Goblin needs two submissions there, one for the plugin and one for the server. The owner sends both and accepts the terms.

Before each release, run:

```bash
./scripts/check_directory.sh
```

It runs Claude's own check in strict mode, then lists what's missing. Until App Goblin is in the directory, a gap on the list doesn't hold up a release.

## What the script checks

| The directory asks for | Where it is | Today |
|---|---|---|
| A valid plugin and marketplace file, a README of 40 words or more, a license named in the plugin | Claude's own check | Passes |
| A square PNG icon, 512 to 2048 pixels, under 2 MB | `plugin/.claude-plugin/icon.png` | Missing, #184 |
| A license file | `LICENSE` | There: all rights reserved, and people may install and use it for free. The directory asks for a license and doesn't say which kind (read on December 31, 2026) |
| A privacy page | `docs/privacy.md` | Missing, #176 |
| A support contact | `docs/support.md` | Missing, #177 |
| Three example prompts that work | `docs/directory/examples.md` | Missing, #178 |

The icon counts only once. The listing keeps the one that's there the first time the plugin is saved or submitted, so it has to be right by then.

A finished issue updates its row here.

## What the tests check

- Every server tool has a title, a plain description and the read-only label, and never asks for money: #179.

## What only the directory can check

The form's **Validate** button runs more than Claude Code does. Pressing it submits nothing. These are the things it could stop on:

- **Installing sgsg.** Scripts that run `pip install`, `uvx` or `git clone` count as installing code in a way the directory can't check. A version number from PyPI isn't enough, even an exact one. Carrying sgsg's code inside the plugin avoids this. Otherwise it has to be `uv run` with a committed `uv.lock`, which a person at Anthropic still reads. For #182.
- **The README.** It becomes the listing's description, and should name everything the plugin runs, sends or fetches. Today it says what the plugin does and costs, and not yet everything it runs or fetches. The directory's page wants it inside `plugin/`, and Claude's own check accepts the one at the top of the repo. For #185.
- **The start hook.** It runs a Python file, and the directory's check only reads shell scripts. So a person at Anthropic reads each new version before it goes live. That's slower, and it isn't a refusal.
- **`.gitattributes`.** The directory refuses a repo whose attributes rewrite files. Ours keeps Windows from changing the line endings of shell scripts, and the page doesn't say whether that counts. If **Validate** stops with "Couldn't validate that repository", look there first.
- **The name.** Nobody else's plugin may be called App Goblin.
- **Size.** A plugin with more than 512 files, or a text file over 256 KiB, waits for a person to read it.

## What the forms ask

**For the plugin:** the repo, the folder `plugin`, a contact email, four statements to agree to, and how it handles data: what it reads, where it sends it, how long it's kept, and whether it's meant for people under 18.

**For the server:** its web address, a name, a line of up to 200 characters, a description of up to 2,000, one to five categories, links to the documentation and the privacy page, the support contact, an icon, use cases, and seven statements to agree to. Each tool has to be tried in Claude first. The listing's short web name can't change later.

The directory's policy bars ads, so the request for support stays out of the tools and their answers.

## Where this comes from

Anthropic's pages, read on December 24, 2026. They change, so read them again before you submit:

- [Plugin checklist](https://claude.com/docs/plugins/pre-submission-checklist) and [submitting a plugin](https://claude.com/docs/plugins/submit)
- [Connector checklist](https://claude.com/docs/connectors/building/review-criteria) and [submitting a connector](https://claude.com/docs/connectors/building/submission)
- [Directory policy](https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy)
