# Changelog

What changed for people who use App Goblin, newest first. `scripts/release.sh` writes each entry.

## 0.2.2 (2026-12-28)

Fixes and a few new things, most of them found by planning a third real app with it.

- Added: say "don't start until I say so" about a part of your plan. It stays in the plan, and nobody builds it before your word
- Added: once you've agreed to the plan, App Goblin tries the parts nobody is sure of before it sets up a repo
- Added: `drain` builds and merges a list of issues in a repo that App Goblin didn't plan
- Added: the slider's page puts all your choices in one line, so a long answer can be copied without the rest
- Changed: on your own computer, `/install-github-app` is now the first way to connect the reviewer, so you copy no token. App Goblin then finds the files that the command leaves, and offers to take them out
- Changed: a note beside a slider can add something new, and you only choose its size
- Changed: before a decision sheet, you're asked which way you lean on the choices that are hard to undo
- Changed: the skills about checks and reviews are shorter, so they explain less than before
- Fixed: you hear that a kind of app can't be built yet before you plan all of it
- Fixed: your yes to the decisions covers App Goblin's own small choices only if you were shown them, and a spec waits for your yes to the interview
- Fixed: when a cut leaves even the smallest size of a feature without something it needs, you're told that too
- Fixed: an app that needs no server isn't told that it costs $5 a month
- Fixed: the advice about Railway's limit says that it covers everything in your workspace, from $10
- Fixed: facts from your private places stay out of the plan and out of decision sheets
- Fixed: a merge counts as your ask only when your own message names the issue or plainly includes it
- Fixed: a second Claude review in a repo that was set up by hand is noticed, and you hear which file to take out. Installing the reviewer beside another one stops now
- Fixed: an app that waits in an open pull request is seen, so nobody puts a starter over it
- Fixed: you hear early that the first pull request is yours to merge, whatever rule you gave
- Fixed: the first page of a web app can be tested and opened
- Fixed: in a rescued app, a clean-up that changes a test of what the app does today waits for you to press Merge
- Fixed: when one change needs two of your yeses, App Goblin says why it waits and how to go on
- Fixed: a long list of answers fits on a phone, and the guesses come first
- Fixed: an interview you haven't agreed to yet no longer brings a warning about private data. You're told to finish the interview first
- Fixed: when who it's for changes, the answers that rest on it are looked at again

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
