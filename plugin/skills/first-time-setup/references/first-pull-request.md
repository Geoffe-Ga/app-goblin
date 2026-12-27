# Ask them to merge the first pull request

This is the first change they let in themselves. It needs no token and nothing on their computer: GitHub runs the checks, they read a summary, and they press **Merge**. Nobody else looks at it, so the summary is what they decide by.

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

## See that it's green

Ask only when every check has passed on the pull request's newest commit:

```bash
python3 "PLUGIN_FOLDER/scripts/github.py" check list OWNER/NAME COMMIT
```

- **`passed`:** go on, if the list holds each check from the last time they ran on the main branch. One that hasn't shown up yet isn't in it.
- **`failed`:** use the `ci-debugging` skill, and push a fix to the same pull request. Don't ask them to merge it anyway.
- **`pending`:** wait, and look again. One case won't end by waiting: once the reviewer's files are on the main branch and there's no token yet, `Claude review` stays pending on every pull request. If that's the only one left, go on, and tell them that GitHub will show it as unfinished.
- **`none`:** right after a push, look again in a minute. If it's still `none`, nothing ran, and waiting won't turn it green. The usual cause is that GitHub has workflows turned off. Ask them to open the repo's **Actions** tab and turn them on, then push again.

## Give them the summary

One paragraph in the chat, in words they'd use. Say what comes in, what they'll notice, what GitHub checked, what nobody checked, and how to undo it. Read the changes before you write it, and don't go by memory. Like this:

> This brings your plan for the booking page into the repo, next to the code, and adds the files for Claude's reviewer. You won't see anything new in the app yet. GitHub ran the app's tests on it and they passed. No other person or reviewer has read it, because the reviewer starts working after this one. If you change your mind later, tell me and I'll take it out again the same way it came in.

Use the same words for the first part of the pull request's own text, so they meet one story and not two. Never say that it's safe or free of bugs.

## Tell them where to press

- **What they'll see:** at the pull request's address, its title and text at the top. Near the bottom, a box says how the checks went. It works in a phone's browser too.
- **What to press:** they read the text, press **Merge pull request**, and then **Confirm merge**. They may leave the message as it is. GitHub may offer to delete the branch afterwards, and that's fine. **Close pull request** is another button, and it turns the change down.
- **How you check it:** run the script that sent you here again, `repo_setup.py next` or `setup_status.py`. `First pull request` moves into `proven`.

**Files changed** shows every line. Tell them that they don't have to understand it, and that you'll explain any line they ask about.

## If they don't want it, or can't

- **They have a question or want a change:** answer it, change the same pull request, wait for its checks, and give them a new summary. An earlier yes was to the earlier version.
- **The button is gray:** read the reason beside it. A draft has to be marked as ready. A conflict is yours to settle.
- **They ask you to press it for them:** this one is theirs. Until a reviewer is connected, their look is the only one a change gets.

## Where this was read

- **Read:** 2026-10-31 at https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/merging-a-pull-request
