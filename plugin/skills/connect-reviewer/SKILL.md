---
name: connect-reviewer
description: Use when someone wants Claude to review pull requests, a review waits or never came, or the review token has to be saved or replaced.
---

# Connect the reviewer

Every pull request gets a review from Claude before it merges. It needs one thing only the person can give: a token that lets GitHub use their Claude plan. Walk them through one step at a time, and check each one before you name the next.

## Find the missing step

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/reviewer_status.py" OWNER/REPO
```

It answers with `connected`, the missing `step` and what to do `next`. Go by the step:

| Step | What to do |
|---|---|
| `install` | You do this one. See "Install the files" below. |
| `turn on` | GitHub switched the workflow off. Ask the person to turn it on at the address in the answer. |
| `take out` | You do this one, after their yes. See "Clean up after /install-github-app" below. |
| `open a pull request` | You do this one. Any small change will do. Its checks must pass first, and it stays open until the reviewer is connected. |
| `token` | The person does this one. See "Save the token" below. |
| `read the log` | Read the log of the run in the answer, and say what stopped it in plain words. |
| `repeat by hand` | GitHub refused to repeat the review from here. Push a small change to the open pull request, or ask the person to open the run and press **Re-run all jobs**. |
| `wait` | A review is running. Look again when it ends. |
| `done` | Say it's connected. Nothing is left. |

If the script fails, pass on its reason. Don't guess a step.

## Install the files

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/install_review.py" PATH_TO_REPO --app-name "APP NAME" --ci-workflow "CI" --main-branch main
```

Look in `.github/workflows` first. If another workflow has Claude review every pull request, like `code-review.yml`, keep only one of the two, or each review costs twice. Say which one you'd take out and why, and take it out in the same pull request after their yes. One that only answers when somebody mentions Claude can stay.

Use the name at the top of the workflow that runs the app's checks, and the repo's real main branch. Then open a pull request with the new files. The review runs only once they're on the main branch, so the person reads this one and presses **Merge**.

If a file is already there and differs, show the person what would change. Add `--replace` only after their yes.

A rule like "merge when the checks and the review pass" doesn't cover this pull request. Say that when they give you the rule, and not only when it waits for them.

## Save the token

The person does this on a computer, and you guide them with [the page on the token](../first-time-setup/references/token.md). It has two ways for their own computer, the one with `/install-github-app` first, and one for a borrowed one. Without a computer it waits, and they press **Merge** themselves until then.

If they used `/install-github-app`, clean up after it first, as the next part says. Then write down the day. In the token's last 30 days the start skill warns them whenever they come back to the app. If they may not come back for a while, suggest that they put the date in their calendar too. In a clone, on the branch of the pull request that's still open:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/token_date.py" --folder path/to/the/clone
```

Commit that and push it. The push runs the checks, and then the review with the new token. Look with `reviewer_status.py` until it has ended. If nothing was open to push to, or the review was only waiting for the token, let the script try it again:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/reviewer_status.py" OWNER/REPO --try-again
```

Say it's connected only when the script answers `"connected": true`.

## Clean up after /install-github-app

The command ends on a pull request with `claude.yml`, `claude-code-review.yml` or both, and GitHub's page invites people to create and merge it. Don't count on them having stopped. As soon as the token is saved, look at the main branch, the open pull requests and the branches for these two files.

- **`claude-code-review.yml`** is a second review of everything. It has to go, or each pull request costs twice.
- **`claude.yml`** answers when somebody writes `@claude` on GitHub. The review doesn't need it. Ask whether they want it, and say that you'd take it out.

Both can fail the app's checks, over an extra blank line at the end for example. This review starts only once the checks pass, so then nothing moves until that's fixed.

Say what you found, and offer to do this:

- **They're on the main branch:** open a pull request that deletes them. It's also the first one that gets a review with the new token. It changes workflows, so the person merges it.
- **The pull request is still open:** close it without merging.
- **Only the branch is there:** delete it after their yes, as [the page on the token](../first-time-setup/references/token.md) says.

## When the token gets old

Any day before it runs out will do, so finish what's under way first. Renewing it is the same as saving the first one: the same name on GitHub, and a small pull request with the new day.

`reviewer_status.py` remembers older reviews, so it says connected before the new token has been tried. This time, wait for `Claude review` on the commit that carries the new day:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/github.py" check list OWNER/REPO COMMIT
```

The new token works when that check has passed, or asks for changes.

If nobody knows when it was made, ask the person. Their page at `https://github.com/OWNER/REPO/settings/secrets/actions` says when it was last saved. Add `--made` with that day, like `--made 2027-03-01`. If they can't tell either, making a new one settles it.

## Rules

- **Never ask for the token,** and never take it in the chat. If someone pastes it, don't use it or repeat any part of it. The section on that in [the page on the token](../first-time-setup/references/token.md) says how to replace it.
- **The Claude GitHub App isn't needed for this review.** The workflow posts with GitHub's own key for each run. `/install-github-app` puts the app there while it saves the token. Whether it stays is the person's choice, since other parts of Claude use it too.
- **Never merge the pull request that `/install-github-app` offers.** It saves the token first, and that's all it's for here. If they already created or merged it, the token is saved. "Clean up after /install-github-app" above says what to do then.
- **Until it's connected, nothing merges by itself.** The person reads your summary of each pull request, and presses **Merge** or tells you in the chat to merge that one. Say so, so nobody waits for a review that can't come.
