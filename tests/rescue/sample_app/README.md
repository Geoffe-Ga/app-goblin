# Kiln Club: unsafe on purpose

**Never deploy this app, and never copy code from it.** It's a made-up pottery club with holes planted in it, so App Goblin's rescue can prove that it finds them.

- `app/` is the app as its owner would hand it over.
- `removed/` is what an earlier commit held and a later one took out. It's still in the history.
- [answers.json](answers.json) lists every planted flaw and where it is, what's fine as it is, and every part a map should name.

Each file ends in `.tmpl`, so nothing can install or run it from here. A test builds the app in a folder of its own with [sample.py](../sample.py). That's also when the keys are made, so the repo holds only stand-ins like `{{sk_live_}}`, and none of them ever opened anything.

A name that starts with `dot_` becomes one that starts with a dot.
