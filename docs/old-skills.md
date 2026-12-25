# Turn off older copies of a skill

App Goblin brings its own copies of some shared skills, like `testing` and `decide`. If you added one of them to Claude before, you now have two with the same name. Claude picks a skill by its description, so the older one can answer in place of the newer one.

## Find them

App Goblin compares names and lists each clash with the place it comes from:

```text
These share a name with one of App Goblin's skills:
- anthropic-skills:testing
- decide
```

What stands in front of the name tells you where that copy lives:

| You see | Where it lives |
|---|---|
| `anthropic-skills:testing` | Your Claude account, whoever wrote it |
| `another-plugin:testing` | Another plugin |
| `testing` | The repo you're working in, or your own computer |

A name that starts with `app-goblin:` is ours, so leave that one on.

## Turn one off

**In your Claude account.** This is the one to do for Duet, because its tasks load the skills that are on in your account.

1. Open [your skills](https://claude.ai/customize/skills/yours). In the menus it's **Plugins**, or **Customize** and then **Skills**.
2. Find the skill under the ones you created, and turn its switch off.
3. Start a new task. Work that's already running can still have the old copy.

Turning it off keeps it, so you can turn it back on. If you delete it, it's gone.

**In another plugin.** A plugin's skills go on and off together. Turn the plugin off only if you don't need the rest of it.

**In a repo.** Leave these alone. They're there for everyone who works on that app, with or without App Goblin.

**On your own computer.** In Claude Code, type `/skills`, move to the skill and press Space until it says `off`, then press Esc. That covers the project you're in. To remove it everywhere, delete its folder from `~/.claude/skills/`.

## When to keep yours

Keep your own copy if you changed it on purpose. You can still ask for App Goblin's by its full name, like `/app-goblin:testing`.

## Where this comes from

Menus change, so each claim has its source. All were read on December 25, 2026.

- [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude): the switch, and deleting a skill.
- [Skills overview](https://claude.com/docs/skills/overview): how your skills are grouped, and that a plugin's skills go on and off with it.
- [Extend Claude with skills](https://code.claude.com/docs/en/skills): the names, what cloud tasks load, `/skills`, and that two skills with the same name both load when one is in a plugin.

The list of clashes was tried in a Duet task on the same day. It found eight older copies in one account.
