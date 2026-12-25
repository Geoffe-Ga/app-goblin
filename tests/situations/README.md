# Recorded situations

Each file here is something that happened once with a skill, written down so it can be checked again after the skill changes. Make them up: never copy a real person's chat, name or app.

```bash
python3 scripts/run_situations.py            # every skill
python3 scripts/run_situations.py version    # only the skills you name
python3 scripts/run_situations.py --since COMMIT    # only what changed since then
```

It's free and needs no network. No AI model takes part, so a pass means that the skill's scripts and sentences still fit the situation. It doesn't mean that Claude would follow them.

To see whether Claude follows them, `python3 scripts/try_situations.py SKILL --spend DOLLARS` tries the same files with a real model. That [costs money or uses up a plan](../../docs/releasing.md#try-the-skills-with-a-real-model).

## Write one

Add `tests/situations/SKILL/NAME.json`. [which-version.json](version/which-version.json) is a small example.

| Name | What it holds |
|---|---|
| `said` | What the person said. Always needed |
| `files` | The folder the skill worked in, as a text for each path |
| `runs` | The commands the skill ran, in order: `command`, the number it ended with as `exit`, and texts it printed as `prints` |
| `leaves` | Files the commands made or changed: the whole text, or a list of parts that a long page has to hold. Any other change to the folder fails |
| `rules` | Sentences of the skill that settled the rest, word for word. Taking one out of the skill fails the situation |

- A command is `python3` and a script in `${CLAUDE_PLUGIN_ROOT}` or `${CLAUDE_SKILL_DIR}`. The skill has to name that script and each option that starts with `--`.
- Scripts get no GitHub key. Leave out a command that writes outside its own folder, because a replay really runs it.
- For a skill with no scripts, `rules` alone is enough.
- When you change a skill on purpose, read the situation again. Change the recording only if the new answer is the right one.
