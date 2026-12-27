# Before step one

Two notes, in one message, before you name the first step: what it costs, and what other people can see. Nobody should find out either one after their repo is made. Then ask whether they want to go on, and wait.

If you can't tell whether they've seen both, show both again.

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

## What it costs

Get the prices from the script. It knows the day each one was read, and refuses one that's too old.

```bash
python3 "PLUGIN_FOLDER/scripts/cost_note.py" show claude
python3 "PLUGIN_FOLDER/scripts/cost_note.py" show github-checks
python3 "PLUGIN_FOLDER/scripts/cost_note.py" show railway
python3 "PLUGIN_FOLDER/scripts/cost_note.py" show database
```

Say each in a line or two, with its price and the day it was read:

- **To build:** the Claude plan. If you could run the script, they have one already, so don't present it as something to buy.
- **To check a private project:** GitHub runs the app's tests on every change, and calls that checks. Say how much it gives them each month, and that checks stop when it's used up unless they've added a card. On a public project they're free.
- **To keep the app awake for real people:** Railway, and only once the app goes live. On its free plan the app sleeps.
- **To remember what people save:** a database, on the same Railway bill. Most apps need one.

Then say that nothing is bought here. Show the whole note, with how to stop paying, just before a step that costs something. For `github-checks` that's when they choose a private repo.

## What other people can see

The app's code lives in a repo, which is its folder on GitHub. They choose whether it's public or private when it's made. Tell them now, because it's hard to take back:

- **Public:** anyone can read all the code, every earlier version of it and the logs of its checks. That includes the planning files, with the answers from the interview. Taking a file out later leaves it in the history. Making the repo private later doesn't remove copies that other people made.
- **Private:** only the people they invite can read it. On GitHub's free plan a private repo has no protected branches and no automatic merging, so GitHub won't stop a merge when the checks fail. You still wait for green checks, but that's your rule and not a lock.

If the interview holds something they wouldn't want read, like a customer's name or a plan for their business, say so when you recommend one.

## Where this was read

The prices carry their own dates. The rest:

- **Read:** 2026-12-23 at https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility
- **Read:** 2026-10-27 at https://docs.github.com/en/get-started/learning-about-github/githubs-plans
- **Read:** 2026-10-27 at https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/automatically-merging-a-pull-request
