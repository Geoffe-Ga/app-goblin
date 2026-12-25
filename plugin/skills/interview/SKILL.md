---
name: interview
description: >-
  App Goblin's Idea and Interview steps. Use when the start skill names this
  one, or someone says "write down my app idea", "add this to my idea" or
  "interview me about my app".
---

# Interview

Get from a sentence to an idea file the person agrees with. They say what they want, and you write it down without improving it.

No app folder yet, or not sure which step this is? Use the `start` skill first.

## 1. Write the idea down

1. **Get the idea.** If they haven't said what they want to build, ask that one question. Ask nothing else yet.
2. **Save their words.** Put what they wrote about the app in a file, outside the app's folder. Use your file tool and not the shell, which can change characters. Keep every typo, and leave nothing out.
3. **Save a summary.** Put a sentence or two in a second file: who it's for and what it does. Use only what they said, and guess nothing.
4. **Add both to the idea file:**

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/interview.py" idea --folder path/to/the/app \
  --words words.txt --summary summary.txt --date 2026-12-24
```

The date is the day they said it, where they are. If the script exits with anything but 0, nothing was added: tell the person why.

Then show them the summary in your reply, and ask them to correct it.

**When the idea changes, add to it.** Run the same command with their new words and a summary of the idea as it is now. The newest part counts, and the older ones show how it got there. Never edit or remove what's already in the file.

**If their words hold a password or a key,** don't save it or repeat it. Put `[a key was here]` in its place, and tell them to replace the key, because it's now in the chat's history.

**If you can't run code here,** write IDEA.md yourself in this form, and attach it so they can keep it:

```markdown
# The idea

## December 24, 2026

**In short:** Your summary.

**In their words:**

> Every line they wrote, with this mark in front.
```

## 2. Ask about it

Ask up to two rounds of questions, with five at most in each, and only what would change what gets built. Then play the answers back.

Only after their yes, in their own message in this chat, add the answers to the end of IDEA.md under the heading `## Interview answers`. That heading is what opens the next step, so don't use it for anything else.
