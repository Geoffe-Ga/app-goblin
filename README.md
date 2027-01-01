# App Goblin

<img src="plugin/brand/goblin.svg" alt="App Goblin, a yellow goblin with a lightbulb on its hat" width="140">

App Goblin is a free plugin for Claude. You bring an idea for an app. It interviews you, helps you choose, writes the plan and builds it in small, tested steps. You make the decisions, and it says why each one matters.

It's made for [Claude Duet](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet) first. It works in Claude Code too, and in Claude chat for planning.

## How far it is

Version 0.3.0 is early, so this is what has been seen to work, as of January 1, 2027:

- **Planning has been used for real.** Its owner took one idea from the first interview to a plan with every feature sized. The interview has changed since then, and no real person has tried the new one yet.
- **Building hasn't been proven from start to end.** The steps to a live web app are all there, and their scripts are tested, but no app has gone all the way yet.
- **Rescuing a half-built app has only been tried on a made-up one.** [What happened](docs/proof/rescue-sample.md).
- **It isn't in Claude's plugin directory,** so you add it from this repo.

## Who it's for

- **You're a junior engineer who wants to become a senior one.** Each choice comes with a recommendation, the reason and the case against it. You practice the part of the job that isn't typing code: what to build, what to leave out and what could go wrong.
- **You have a job to automate that no AI product was made for.** You know the work and don't need to know how to code. The interview is about your work, and technical words get explained when they come up.
- **You have a half-built app** from another tool. It finds out who holds the accounts, makes a backup and looks for leaks before it changes anything.

## What happens

| Step | What App Goblin does | What you do |
|---|---|---|
| Idea and interview | Writes your idea down in your words, then asks one question at a time. Each one says what it decides, and most come with a recommendation and the case against it | Answer, by text or voice |
| Decide | Makes a page of choices, with the trade-offs of each | Pick |
| Plan and size | Writes the plan wide on purpose, with a slider for every feature | Cut it down to a first version |
| Repo | Sets up a GitHub repo where every change is tested | Open the accounts, merge the first change, and connect Claude's reviewer, which takes a computer |
| Build | Files the plan as small issues. Then it builds, tests and reviews them one at a time | Say yes to the list, and to anything risky |
| Launch | Puts it online as a test version first, and shows each cost before you pay it | Try it, then say yes |
| After that | Turns "this button is broken" into an issue, and says where all your apps stand | Use your app |

It asks for one yes after each planning step. In between it works by itself, and you can stop after any step and come back by asking "where were we?"

## What it can build

| Kind of app | Plan it | Build it |
|---|---|---|
| **Web app:** anything that opens in a browser | Yes | Yes, as an experiment |
| **iPhone, Apple Watch or Mac app** | Yes | Not yet |
| **Anything else,** like a browser extension or a plugin | Yes | Not yet |

If your idea is a kind it can't build, it says so before the interview gets going. The plan is yours to keep and to build elsewhere.

## What it costs

App Goblin is free. Other companies charge for some of what an app needs. Prices are in US dollars:

| What | When you need it | Price |
|---|---|---|
| A Claude plan | To build anything, and to use Duet | From $20 a month for Pro |
| GitHub | For the app's code and its checks | Free for a public repo. A private one gets a free amount of checks each month |
| Railway, which keeps the app online | Only once it goes live | From $5 a month. On the free plan, the app sleeps when nobody uses it |

The Claude price was read on December 27, 2026, and the others on December 23 to 25. [The page on costs](plugin/references/costs.md) has the details, and how to stop paying. App Goblin shows you each one again before you reach it, and never pays for you.

Building uses your Claude plan's limits. Nobody has measured how much a whole app uses.

## Add it

1. In a browser, open [Claude's plugins page](https://claude.ai/customize/plugins), signed in to the account you use for Duet.
2. Choose **Add**, then **Add marketplace**. That's Claude's word for a list of plugins, and this repo is one.
3. Enter `Geoffe-Ga/app-goblin`.
4. Select **App Goblin**, then **Add**.
5. If you see **Sync automatically**, turn it on, so that new versions reach you.
6. Start a **new** chat, and ask "Which version of App Goblin do I have?" It answers with a number, like `App Goblin 0.2.1`.

Then say **"build me an app"**. If something goes wrong, [the ten most likely problems](docs/help/what-went-wrong.md) have an answer each.

Duet needs a paid plan, and isn't available everywhere. [The install page](docs/install.md) says where it works, and how to add App Goblin only in Claude Code, update it or remove it.

Anthropic doesn't check a plugin that you add this way. You can read all of its code here, and [what it keeps](docs/privacy.md).

## More to read

- [What changed in each version](CHANGELOG.md)
- [What building App Goblin taught us](docs/proof/own-build.md), mistakes included
- [The idea](docs/goblin/IDEA.md), [the decisions](docs/goblin/DECISIONS.md) and [the full spec](docs/goblin/SPEC.md), as an example of the plan it writes

## Development

Needs Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pre-commit install
./scripts/check-all.sh
```

`check-all.sh` is also what CI runs. Mutation tests are slow, so they only run by hand: `./scripts/mutation.sh`.

| Folder | What's in it |
|---|---|
| `plugin/` | What people install: skills and their scripts |
| `.claude-plugin/` | Lets Claude find the plugin in this repo |
| `app_goblin/` | The Python package, the small server |
| `tests/` | Tests |
| `scripts/` | The checks |
| `.claude/` | Skills and rules for the agents that build this repo |
| `docs/goblin/` | The plan |

## License

Copyright (c) 2026 Geoffe-Ga. All rights reserved.

You may install and use App Goblin for free. All other rights are reserved. [The license file](LICENSE) names what this doesn't cover.

Set up with [Start Green Stay Green](https://github.com/Geoffe-Ga/start_green_stay_green).
