# Save the review token

Claude's reviewer runs on GitHub, and this token lets it use the person's Claude plan. Each review uses some of that plan. The token works for one year, and whoever holds it can use up the plan, so it's handled like a password: it goes into the repo's secrets on GitHub, and nowhere else.

It never goes in the chat. Say that before they start, and don't offer to hold it, check it or save it for them.

It takes a computer with a terminal, a paid Claude plan and admin rights on the repo. Ask which computer they'd use, and give them only that part:

- **Their own:** one of the first two parts below.
- **One they borrow from somebody they trust:** the third one. If that's on another day, building goes on until then, as [the page for a phone](phone.md) says. They bring their phone and what they need to sign in to GitHub and to Claude, and read your steps on the phone while they type on the computer.
- **A shared one, like in a library, or none:** wait, and go by [the page for a phone](phone.md). Until there's a token, they read each pull request and press **Merge** themselves, and building goes on.

## On their own computer, with /install-github-app

Offer this one first. The token goes straight into the repo's secrets, so nobody has to copy it. It also puts the Claude GitHub App on the repo. Say before they start that the review doesn't need that app, and that it may read and change the code, the workflows and the pull requests of each repo it's given.

Take `claude setup-token` below if they'd rather not have the app, if a step here fails, or if a new token has to replace an old one. Nobody has read yet what this command does with a secret that's there already.

1. Open a terminal. On a Mac it's the app called Terminal, and on Windows it's PowerShell. https://code.claude.com/docs/en/terminal-guide shows how.
2. Type `claude --version`. If that isn't found, install Claude Code as https://code.claude.com/docs/en/setup says, and open a new terminal.
3. The command needs the GitHub CLI. If they don't have it, https://docs.github.com/en/github-cli/github-cli/quickstart says how to install it and sign in. It's a step for their terminal, never one for you.
4. Get the repo there with `git clone https://github.com/OWNER/REPO`, and then `cd REPO`. Type `claude`, and sign in to the Claude account that has the plan if it asks.
5. Type `/install-github-app`. If it says that a permission is missing, they run the command it shows and start this step again.
6. A page for the Claude GitHub App opens. They choose **Only select repositories** and this repo, install it, go back to the terminal and press Enter. If the app is there already, nothing changes.
7. They pick **Set up GitHub Actions workflows**. In the list, they take the mark off the pull request review and leave the one for `@claude` mentions. If they're asked about a `claude.yml` instead, they pick **Skip workflow update (configure secrets only)**.
8. They choose the long-lived token from their Claude subscription, and not an API key. If it never asks, Claude Code has an API key and would save that one, which costs extra and which the reviewer can't use. Then they press Esc and take the other way.
9. They pick **Yes, make these changes**.
10. **Stop when GitHub offers a pull request.** The token is saved by then. They close that page and don't create it. The page invites them to, so say this before they start. If they did it anyway, nothing is lost: the `connect-reviewer` skill says how to clean up.
11. They open `https://github.com/OWNER/REPO/settings/secrets/actions`. `CLAUDE_CODE_OAUTH_TOKEN` has to be on the list. GitHub shows the name and never the token.

**The branch it pushed stays on GitHub.** It holds only the workflow file for `@claude`, and that does nothing outside the main branch. Taking it away is your job: once the reviewer is connected, look for a branch that differs from the main branch only by files for Claude in `.github/workflows`, name it, and delete it after their yes. If a branch holds anything else, leave it alone.

## On their own computer, with claude setup-token

1. Open a terminal. On a Mac it's the app called Terminal, and on Windows it's PowerShell. https://code.claude.com/docs/en/terminal-guide shows how.
2. Type `claude --version`. If that isn't found, install Claude Code as https://code.claude.com/docs/en/setup says, and open a new terminal.
3. Type `claude setup-token`. A browser opens. They sign in to the Claude account that has the plan, and approve.
4. If the browser shows a code, they paste it into the terminal, where it says `Paste code here`.
5. The terminal prints the token. They copy all of it. It isn't kept anywhere, so it can't be looked up later.
6. They open `https://github.com/OWNER/REPO/settings/secrets/actions/new`, type `CLAUDE_CODE_OAUTH_TOKEN` as the name, paste the token as the secret, and press **Add secret**.
7. They close the terminal window, and copy any other word, so the token isn't left to be pasted by accident.

## On a borrowed computer

Whoever runs a computer can see what's typed on it, so this is only for one that belongs to somebody they trust. If Claude Code isn't on it yet, they ask that person before they install it.

1. Open a private window in the browser. Everything below that needs a sign-in happens in there.
2. Do steps 1 to 3 of `claude setup-token` from above. `/install-github-app` isn't for here, because it would leave them signed in to more. When the browser opens by itself, press nothing there. It may already be signed in as the computer's owner, and then the token would belong to them. Copy the address that the terminal shows, and open it in the private window.
3. Sign in, approve, and paste the code from the browser into the terminal.
4. Copy the token, and save it in GitHub's secret form, in the private window, as in step 6 of `claude setup-token`. That's the only place it's saved: no note, no file, no mail to themselves and no photo.
5. Close the terminal window, and copy any other word. Windows can keep a list of what was copied: press the Windows key and V, and then **Clear all**.
6. Sign out of GitHub and of Claude, and then close the private window.

If they signed in to Claude Code itself on that computer, they also type `claude auth logout`.

## Prove it

A saved token can still be cut short or belong to another plan. Go back to the `connect-reviewer` skill. It writes down the day, never the token, and lets the review run. It's connected when its script says so.

## If the token turns up in the chat

It can also be in a screenshot, a comment or a file. Don't use it, and don't repeat any part of it: not in your answer, a command, a note or a commit. Then say something like this:

> That's your token, and it's now in this chat's history, so let's replace it. I haven't used it. It still works for anyone who has it, so first take it off the list at https://claude.ai/settings/claude-code, under **Authorization tokens**. Your phone is fine for that. Then make a new one the same way, and save it on GitHub under the same name.

A new token doesn't switch the old one off, and neither does deleting it on GitHub. Taking it off the list comes first, because every sign-in to Claude Code has a line there, and two from the same day look alike. If they can't make a new one today, reviews wait and building goes on.

## Where this was read

- **Read:** 2026-12-25 at https://code.claude.com/docs/en/authentication.md
- **Read:** 2026-12-25 at https://code.claude.com/docs/en/troubleshoot-install.md
- **Read:** 2026-12-27 at https://code.claude.com/docs/en/github-actions.md and https://docs.github.com/en/github-cli/github-cli/quickstart. On that day one person used the command. The token was saved and worked. Its pull request was merged by mistake, and its files failed the app's checks
- **Read:** 2026-11-20 at https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets
- **Read:** 2026-09-27 at https://github.com/anthropics/claude-code/issues/56987 for where the list of tokens is
