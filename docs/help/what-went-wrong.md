# What went wrong?

Ten problems that you're likely to meet, each with what you see and what to do. Find the words that look like yours.

**No newcomer has tried App Goblin yet.** So these come from its own build, from the first two plans that its owner made with it and from rehearsals that Claude played. Each one has its date. The list changes once other people have tried it. Dates are Pacific time.

| What you see | Go to |
|---|---|
| An older version number, or `can't open file '/scripts/...'` | [1](#1-this-chat-has-an-older-version) |
| Claude does the step, but not the way App Goblin does | [2](#2-an-older-skill-answers-instead) |
| "App Goblin can plan this kind of app, and can't build it yet" | [3](#3-it-cant-build-your-kind-of-app) |
| You agreed, and it says that the answers wait for a yes | [4](#4-your-thumbs-up-didnt-count) |
| A new chat doesn't know the plan you made in another one | [5](#5-your-plan-is-stuck-in-another-chat) |
| "Can't reach" your repo | [6](#6-it-cant-reach-your-repo) |
| No connection to App Goblin's server | [7](#7-the-server-cant-be-reached) |
| A pull request about Claude workflows that you didn't expect | [8](#8-a-claude-command-opened-a-pull-request-of-its-own) |
| `Claude review` stays yellow | [9](#9-the-review-never-comes) |
| A red check on a change that looks fine | [10](#10-a-check-is-red-and-the-change-looks-fine) |

## Adding it

### 1. This chat has an older version

**What you see:** you ask which version you have, and the number is lower than [the newest one](../../CHANGELOG.md). Or a step in version 0.2.0 stops with `can't open file '/scripts/...'`, which 0.2.1 repaired.

**Why:** a chat or task that's already open can keep the version it started with.

**What to do:** start a new chat or task, and say "where were we" with the name of your app. If that one has the old version too, open [the plugins page](https://claude.ai/customize/plugins) and choose **Check for updates** for the marketplace.

**When it happened:** December 26, 2026. A task that was open during a release stayed on 0.2.0. A new one had 0.2.1 [26 seconds after the release](../proof/duet-load.md#how-long-an-update-takes). **Check for updates** hasn't been tried, because nobody has needed it yet.

### 2. An older skill answers instead

**What you see:** you ask for tests or a decision sheet, and Claude goes its own way without mentioning your app's plan.

**Why:** some of App Goblin's skills also exist elsewhere, under the same name. If you added one to Claude before, the older copy can answer.

**What to do:** ask "Does another skill share a name with one of App Goblin's?" Then turn off the older copies in your Claude account, as [this page](../old-skills.md) shows. Start a new chat afterwards.

**When it happened:** December 25, 2026. One account had eight older copies. Two days later, after most had been turned off, a new task listed two.

## Planning

### 3. It can't build your kind of app

**What you see:** "App Goblin can plan this kind of app, and can't build it yet." It names what's missing.

**Why:** it needs a first version to start from, a way to see that the app works and steps to get it to people. Today it has those for web apps only.

**What to do:** pick one of these, and tell it which.

- Ask whether a web app would do the job. A web app opens on a phone too.
- Plan it anyway. The plan is yours, and another builder can work from it.
- Wait until App Goblin learns that kind.

**When it happened:** December 26, 2026, with a browser extension. It was tried again the next day: the planning goes on, and the step that makes the repo stops with the same words.

### 4. Your thumbs-up didn't count

**What you see:** you put a thumbs-up on its message, and it still says "The answers in IDEA.md wait for a yes."

**Why:** App Goblin writes down which message said yes, so that nobody else can say it for you. A reaction isn't a message.

**What to do:** type your answer. "Yes" is enough, or "yes, but change number 3".

**When it happened:** December 26, 2026, in the second plan. It was tried again the next day: the script refused a yes without a message, and took one with it.

### 5. Your plan is stuck in another chat

**What you see:** you planned in a Claude chat, went to Duet or Claude Code to build, and it finds no app.

**Why:** a chat that can't run code can't save files where the next one looks. It attaches them to its messages instead.

**What to do:** download the files from the first chat: `IDEA.md`, `DECISIONS.md`, `spec.json`, `SCOPE.md` and any others it gave you. Attach them in the new chat and say "carry on with my app". It reads your choices from them, and asks for one yes before it goes on. It doesn't ask you to choose again.

**When it happened:** December 24, 2026, [in a rehearsal](../proof/other-apps.md) with a made-up person. The first try got stuck. The second went through, after a repair.

## Your repo

### 6. It can't reach your repo

**What you see:** "Can't reach" and the name of your repo. It may tell you to install the Claude GitHub App, even when you already have it.

**Why:** the name is wrong, the Claude GitHub App wasn't given that repo, or this Duet task wasn't. App Goblin can't always tell which.

**What to do,** in this order:

1. Check the name. It's the last two parts of the repo's address, like `your-name/salon-booking`.
2. In Duet, say "Add my repo to this task" with that name, and ask App Goblin to look again.
3. If that's refused, open [your GitHub apps](https://github.com/settings/installations) and press **Configure** beside Claude. Add the repo under **Repository access**, and press **Save**.

**When it happened:** December 27, 2026, in a Duet task. A repo that the task didn't have got this message, although the task was connected to GitHub. App Goblin's own repo could be read as soon as it was added. Step 3 comes from [GitHub's help](https://docs.github.com/en/apps/using-github-apps/reviewing-and-modifying-installed-github-apps) and wasn't needed.

### 7. The server can't be reached

**What you see:** Claude says that it has no connection to App Goblin's server, or that an address at `geoffe-gallinger.com` was refused.

**Why:** a Duet task may open only some addresses on the internet, and this one may not be among them.

**What to do:** nothing. No step needs the server. It only answers which version is newest and which step comes next, and App Goblin finds the step by itself.

**When it happened:** December 26, 2026, and again the next day in another task. The skills and scripts worked in both. [#820](https://github.com/Geoffe-Ga/app-goblin/issues/820) is still open.

### 8. A Claude command opened a pull request of its own

**What you see:** a pull request that adds two files with "Claude" in their names to `.github/workflows`. App Goblin never mentioned it.

**Why:** Claude Code's command `/install-github-app` opens it. One of the two files is a second reviewer, and it takes its rules from the very change that it reviews.

**What to do:** close it without merging. Keep the token that the command saved, because App Goblin's own reviewer uses the same one. If it's merged already, ask App Goblin to take both files out again.

**When it happened:** December 24, 2026, in App Goblin's own repo. It was merged, and [the main branch turned red](../proof/own-build.md#3-a-setup-command-turned-the-main-branch-red). Taking the files out fixed it.

### 9. The review never comes

**What you see:** every check on a pull request is green, but `Claude review` stays yellow. It says "Waiting for the reviewer to be connected".

**Why:** the reviewer needs a token from you, and that step takes a computer. Until it's done, no review can come, however long you wait.

**What to do:** ask "Is the reviewer connected?" App Goblin looks at GitHub and names the one step that's missing.

- **At a computer:** let it take you through that step. Save the token only in GitHub's own form, and never paste it in a chat.
- **With only a phone:** don't wait for the review. Read App Goblin's summary, and press **Merge** yourself.

**When it happened:** December 24, 2026, in a rehearsal, where nothing would ever have been merged. App Goblin's own first pull request was merged by hand that day, before there was a reviewer. The question was tried on December 27, and the answer was "The reviewer is connected."

### 10. A check is red, and the change looks fine

**What you see:** a pull request with a red cross, although nothing in it has to do with what failed.

**Why:** usually something around the change moved. Another change was merged first and the two don't fit, or a package it uses has a new security warning.

**What to do:** say "The checks are red, find out why." App Goblin reads the log, and repairs the cause in the same pull request or in one of its own. Don't merge it anyway, and don't run the same check again until it happens to pass.

**When it happened:** three times on December 24, 2026, in App Goblin's own repo. Once it was [an old package](../proof/own-build.md#1-the-repos-very-first-checks-failed). Twice, two good changes [broke each other](../proof/own-build.md#5-two-good-changes-broke-each-other), and the second time that [reached the main branch](https://github.com/Geoffe-Ga/app-goblin/issues/547). A small repair turned each one green.

## Something else?

Ask "where were we?" first. App Goblin looks at your app and says which step it's on, and often that's the answer. If App Goblin itself is what's broken, [open an issue](https://github.com/Geoffe-Ga/app-goblin/issues/new). Everybody can read it, so leave out names, keys and anything private.
