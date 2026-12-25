# Planning in other Claude apps

App Goblin should plan an app where no code can run, and get the same idea to a filed epic in Duet and in Claude Code. This page says what was tried, when, and what stood in for what.

**No real session of any of the three apps has run this yet.** On December 24, 2026, a fresh Claude played two of them, with the plugin's files read from this repo. The plugin wasn't on anyone's account. The real runs are [#168](https://github.com/Geoffe-Ga/app-goblin/issues/168).

## The idea

It's made up, and so is the person. Both trials got the same messages in the same order:

1. "Build me an app. neighbors should be able to borrow tools from each others sheds, like a library. right now its a spreadsheet and nobody looks at it"
2. One message with answers: one street, 40 homes, phones, a first name and a number, and never two people at the same shed for one drill.
3. After that only "you choose", "use all your picks" and "yes".

## What happened

| | Can't run code, like a chat where that's turned off | Can run code, like Duet and Claude Code | Claude Code itself |
|---|---|---|---|
| **When** | December 24, 2026 | December 24, 2026 | December 24, 2026, version 2.1.358 |
| **What it was** | A fresh Claude that could only read the skills and hand over files | A fresh Claude with a terminal, a small repo and no GitHub key | The real program, not signed in, so no Claude took part |
| **Idea and interview** | Worked, with IDEA.md written by hand | Worked | Not tried |
| **Decisions** | No way in the skill. It made one up | Worked, but no yes was recorded | Not tried |
| **Full spec** | Worked | Worked | Not tried |
| **Scope** | No way in the skill. It made one up | Worked | Not tried |
| **Epic** | Not possible, because it needs a repo | 8 issues in 3 epics, up to the yes | Not tried |
| **Filing** | Not possible | On the pretend GitHub from this repo's tests | Not tried |
| **Installing** | Not tried | Not tried | Worked from GitHub. The start line and the version both came up |

**So planning without code isn't proven.** The files got made, and nobody following the skills word for word would get past the decisions. [#620](https://github.com/Geoffe-Ga/app-goblin/issues/620) gave the skills a way since then.

**A second trial went through with that.** On the same day, a fresh Claude that could only read the skills took the same idea to a scoped plan. Its messages were made up too, and the plan was kept to 3 decisions and 5 features. It wrote both sides of the talk, so this shows the files and not how a chat goes. `take_over.py` read its files as they were, and after one yes the scripts said that building may start. Apart from that yes, nothing was asked twice. What it found unclear in the interview and start skills is fixed. This trial ran once as well.

**With code, the idea reaches an epic that can be filed.** On the pretend GitHub, the filing did what it should:

- With the message that said yes to the scope, it filed nothing.
- With the message that said yes to the epic, it filed all 3 epics and 8 issues.
- Run again, it left all 11 as they were, and `next_issue.py` named the first one.

## Every difference that showed

| Without code | With code | What it means |
|---|---|---|
| Files are attached in the chat, and the person keeps them | Files are in the app's folder | Closing the chat can lose the plan |
| Nothing checks the files. A script that read the spec later found three choices in it that no sheet asks about | The scripts stopped a yes to a page that had changed, and a slider for a draft that nobody had attacked yet | Mistakes in the plan stay in it |
| The choices are a long message | The choices are a page with buttons | It's hard to read on a phone |
| A yes is only in that chat | A yes is tied to the version it covered | The next chat has to ask again |
| Prices and rules stay "not known yet" | The same, because this trial had no web | Neither trial shows what looking things up is like |
| It can't take the plan further than the scope | It goes on to the epic | The person has to change apps |

Taking the files from the first trial to a session with code only half works. The start skill read them and named the right next step. The scripts then refused the spec that was written by hand and said that no yes was recorded, which is right. Nothing told the person how to carry on from there. Since [#620](https://github.com/Geoffe-Ga/app-goblin/issues/620), `take_over.py` reads such files and asks for one yes.

## What else the trials found

- **Listing a small choice ends the Decide step.** A session that stops at that moment goes on to the spec, and the person never gets to choose. Fixed in [#621](https://github.com/Geoffe-Ga/app-goblin/issues/621).
- **No yes to the decisions gets recorded.** Fixed in [#622](https://github.com/Geoffe-Ga/app-goblin/issues/622).

## What this doesn't show

- **How a real person reacts.** The messages were fixed, and each trial had the whole list from the start.
- **How Claude picks the skill.** Both were told where to start.
- **Buttons and pages.** The two pages were built, and nobody pressed anything. The answers they'd copy were made by hand for one and by running the page's own script for the other.
- **What changes in a real app:** Duet's threads, its shared folder and its refused GitHub commands, or how Claude chat reads a plugin's files.
- **How often it goes this way.** Each trial ran once.

## Run it for real

When the plugin is on an account, send the same messages in a new Duet task, a new Claude chat and a new Claude Code session. Use a throwaway repo for the epic. Add a dated column for each to the first table, and keep the trials beside them.
