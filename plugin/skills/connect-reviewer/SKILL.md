---
name: connect-reviewer
description: Connect Claude's code review to an app's GitHub repo, step by step. Use when someone wants pull requests reviewed by Claude, asks why a review is waiting or never came, or needs to save or replace the review token.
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

Use the name at the top of the workflow that runs the app's checks, and the repo's real main branch. Then open a pull request with the new files. The review runs only once they're on the main branch, so the person reads this one and presses **Merge**.

If a file is already there and differs, show the person what would change. Add `--replace` only after their yes.

## Save the token

Tell the person first what it does: each review uses some of their Claude plan, and the token works for one year. It takes a computer with Claude Code on it, and admin rights on the repo.

1. In a terminal, run `claude setup-token` and approve it in the browser.
2. Copy the token it prints.
3. Open `https://github.com/OWNER/REPO/settings/secrets/actions/new`.
4. Name it `CLAUDE_CODE_OAUTH_TOKEN`, paste the token as the secret, and press **Add secret**.

Then prove it on the pull request that's still open:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/reviewer_status.py" OWNER/REPO --try-again
```

Say it's connected only when the script answers `"connected": true`.

## Rules

- **Never ask for the token,** and never take it in the chat. If someone pastes it, don't use it or repeat it. Say that it's now in the chat's history, and that the safe thing is to make a new one and save that.
- **The Claude GitHub App isn't needed for this review.** The workflow posts with GitHub's own key for each run. If the person has the app for something else, leave it alone.
- **Steer clear of `/install-github-app` here.** It saves the token, but it also opens a pull request with two more workflows. One is a second review that takes its rules from the pull request it judges. If they already ran it, the token is saved: close that pull request without merging it.
- **Until it's connected, nothing merges by itself.** The person reads each pull request and presses **Merge**. Say so, so nobody waits for a review that can't come.
