# Changelog

What changed for people who use App Goblin, newest first. `scripts/release.sh` writes each entry.

## 0.2.1 (2026-12-27)

Repairs and better questions, found by planning two real apps with it.

- Fixed: the commands on a skill's extra pages run. Until now, a launch or a rescue could stop at one
- Fixed: your yes to the interview is recorded in the right place, so you aren't asked for it again
- Fixed: what comes before the first questions has one order, so you don't answer up to three times before the interview begins
- Fixed: if a product already does the whole job, you hear about it before any questions
- Fixed: when an answer turns your app into another kind, App Goblin notices. It says what's missing for a kind it can't build, and stops before it sets up a repo for one
- Added: the interview asks what your app can see, who pays for its AI, what the sites it needs allow, and what you've already promised your customers
- Added: questions for something that people add to Claude, like a plugin or a connector. App Goblin can plan one, and can't build it yet
- Added: the folder where your app's files wait can get a new name once your app has one

## 0.2.0 (2026-12-26)

The first version with the whole path in it, from an idea to a live app. It brings more than 200 changes together, so this lists what you can do and not each one.

- Added: say "build me an app" or "where were we", and it finds the step you're on
- Added: an interview about your idea, by text or voice, that can read your notes, documents and screenshots
- Added: a sheet of choices with a recommendation, and the case against it, for each
- Added: a full spec, then sliders to pick the size of every feature
- Added: a repo of your own with automatic checks and a reviewer, set up one proven step at a time
- Added: a plan filed as issues, then built, reviewed and merged one at a time, with your yes before anything risky
- Added: a look of your own, chosen from live samples, with a check that people can read and press everything
- Added: a launch on Railway, with the cost before each paid step, a backup and a way back
- Added: a rescue for a half-built app: it finds the leaks, closes them, then cleans up the code
- Added: report a problem or an idea in one sentence, and see where all your apps stand
- Changed: the server's address is now geoffe-gallinger.com/workshop/app-goblin/mcp

## 0.1.0 (2026-12-25)

- Added: the plugin, with a skill that prints its version (#1)
