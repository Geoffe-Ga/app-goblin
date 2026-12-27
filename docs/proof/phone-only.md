# Connecting the reviewer from a phone alone

**Not proven yet.** This page holds what reading could settle, and the one trial that's left. Until somebody has run it on a real phone, the goblin tells people with only a phone to keep pressing **Merge** themselves ([the page it goes by](../../plugin/skills/first-time-setup/references/phone.md)).

The hard part is one command, `claude setup-token`. It needs a terminal, opens a sign-in in the browser, and prints a token that may go nowhere but GitHub's secret form.

## Ruled out by reading, December 25, 2026

| Way | Why not |
|---|---|
| Claude runs the command in a chat | The token would be printed in the chat's history |
| A terminal app on the phone | Claude Code's [list of systems](https://code.claude.com/docs/en/setup.md) has no phone on it. Others have made it run on Android, in ways nobody promises to keep working |
| Somebody else's GitHub Action that signs in | It would hold the key to the person's Claude plan |
| [Claude's own Code Review](https://code.claude.com/docs/en/code-review.md), which needs no token | It's for Team and Enterprise plans, and it gives no verdict that App Goblin's merge gate could go by |
| An API key, made and saved in the browser | It could work from a phone. But each review would cost extra on top of the plan, and the reviewer's workflow only takes a token today |

## Left to try: a codespace

A codespace is a computer that GitHub runs, with a terminal in the browser. A personal account gets [120 hours of computing and 15 GB of storage a month](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces) for free, and with no card on the account it stops there (read on a copy from November 10, 2026).

It may well fail. [A user reported](https://github.com/anthropics/claude-code/issues/66332) that the sign-in from an Android phone ended on an address that the phone couldn't reach, `claude setup-token` included. Claude Code's [help page](https://code.claude.com/docs/en/troubleshoot-install.md) now describes a second address, which gives a code to paste. The trial shows whether that's enough.

`/install-github-app` runs in a codespace's terminal too, and it saves the token without anyone copying it ([its steps](../../plugin/skills/first-time-setup/references/token.md)). Nobody has tried that one from a phone either.

### What the trial needs

- A phone, and no computer within reach.
- A GitHub account with admin rights on a repo where the reviewer's files are installed and a pull request waits for its review.
- A Claude plan that includes Claude Code.

### The steps

1. In the phone's browser, open https://github.com/codespaces and start a blank codespace.
2. In its terminal, install Claude Code with the command for Linux on [its setup page](https://code.claude.com/docs/en/setup.md).
3. Type `claude setup-token`. Copy the address that the terminal shows, and open it in another tab.
4. Sign in and approve. If a code appears, paste it into the terminal. If the browser ends on an address that starts with `localhost`, write that down. That's the reported failure.
5. Copy the token by pressing and holding, and check that no line break or space came with it.
6. Save it in the repo's secret form, as [the token page](../../plugin/skills/first-time-setup/references/token.md) says.
7. Delete the codespace, so the token isn't left on its screen.
8. Ask the goblin whether the reviewer is connected. Only its script's answer counts.

Try it once on an iPhone and once on an Android phone, because the two browsers differ in copying and in signing in.

### What to write down

One row for each try, with no names and never any part of a token:

| Date | Phone and browser | Got as far as step | What happened |
|---|---|---|---|

If one way works on both phones, it becomes the page's answer. If it works on one, the page says which. If it works on neither, the page says so and the person keeps pressing **Merge**.
