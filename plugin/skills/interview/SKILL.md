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
2. **Save their words.** Put what they wrote about the app in a file in a temporary folder, and not in the app's own. Use your file tool and not the shell, which can change characters. Keep every typo, and leave nothing out, except what the rules below name.
3. **Save a summary.** Put a sentence or two in a second file: who it's for and what it does. Use only what they said, and guess nothing. It goes in the file and to them, so write "a plant reminder for one person", not "you" or "they".
4. **Add both to the idea file:**

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/interview.py" idea --folder path/to/the/app \
  --words words.txt --summary summary.txt --date 2026-12-24
```

The date is the day they said it, where they are. If the script exits with anything but 0, nothing was added: tell the person why.

Show them the summary and ask them to correct it, in the same message as your first questions. If there's sensitive data to talk about, that message goes first, on its own.

**When the idea changes, add to it.** Run the same command with their new words and a summary of the idea as it is now. The newest part counts, and the older ones show how it got there. Never edit or remove what's already in the file.

**Look for [sensitive data](references/sensitive-data.md) in every message of theirs, the first one included.** That's health, children, money and proof of who someone is. If the app would hold any of it, read that page before you save or answer. It says what to tell them before your next question, and when to advise a professional before anything is designed.

**If their words hold a password or a key,** don't save it or repeat it. Put `[a key was here]` in its place, and tell them to replace the key, because it's now in the chat's history.

**If they tell you something private about a real person,** like "my son Theo has asthma", put `[a name was here]` in place of the name before you save anything. Do the same for an address or a birthday. The file can end up in a repo that others can read. Say what you left out, and save it as they wrote it only if they ask you to.

**If you can't run code here,** write IDEA.md yourself in this form, and attach it so they can keep it:

```markdown
# The idea

## December 24, 2026

**In short:** Your summary.

**In their words:**

> Every line they wrote, with this mark in front.
```

## 2. Ask about it

Up to two rounds, with five questions at most in each, and only what would change what gets built.

1. **Read [the questions](references/questions.md).** Six topics matter. Find the ones their words don't settle.
2. **Ask round one** in one message, under the summary. If their words settle everything, skip to the play-back.
3. **Save what they answer** with the command from part 1, word for word. Put your questions in a third file and add `--asked questions.txt`, because a "yes" means nothing without them. The new summary covers the idea with their answers in it. Where they said "you choose", it says the choice is App Goblin's.
4. **Ask round two** only about what's still open or what the answers brought up, under the new summary. Save those answers too.

If they'd rather not answer something, go on without it. If they say "just build it", stop asking and play back your guesses.

## 3. Play it back

Say in a few short lines what you'll take into the next step: who it's for, what the first version does, what it must never do, what it remembers, where it runs and what done looks like. If it would hold sensitive data, say which kind and what they chose. Mark each guess of yours as a guess. Ask whether it's right.

A correction changes the play-back, so show it again and ask again. Only after their yes, in their own message in this chat, add it to the end of IDEA.md under the heading `## Interview answers`. That heading is what opens the next step, so don't use it for anything else. If they chose to get advice first, the yes waits until they've had it.
