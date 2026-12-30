---
name: repo-setup
description: Use when the scope has a yes and the app needs its repo, starter app and checks.
---

# Repo setup

Turn a scoped plan into a repo where every change is checked. A script proves each step from GitHub, so you can stop anywhere, and a new chat carries on at the right step.

## 1. Make sure it's time

Run this with the message that said yes to the scope, before anything else:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/spec.py" ready --folder path/to/the/app --message ID
```

Then check that App Goblin can build this kind of app. KIND is what the plan says it runs on now. A shop or a game that opens in a browser is a `web-app`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/packs.py" ready KIND
```

If either one exits with anything but 0, tell the person what it says and stop there.

If there's no `docs/goblin/TRIES.md`, nobody has looked yet for what could sink the plan. Do that first, as [trying it first](../write-spec/references/try-first.md) says.

If they've never had a repo, or Claude can't reach GitHub, use the `first-time-setup` skill first. An app that somebody already began building has code to keep, so it gets the `rescue-audit` skill and never a starter.

If there's a repo already, go to step 3. It finds out how far it is. If `Starter` comes next there and they haven't said yes to a `SETUP.md`, come back to step 2.

## 2. Agree on the repo

Write the page that they'll say yes to:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/repo_setup.py" choose --folder path/to/the/app --repo OWNER/NAME --readers private --parts python:backend,typescript:frontend
```

- **`--parts`** follows `DECISIONS.md`. For a server and a page, it's the one above. For one language, name it alone, like `python`. The script lists the ten it knows. If theirs isn't there, say so and stop.
- **`--readers`** is `private` or `public`. Recommend one the way [the page on recommending](../../references/teaching.md) shows, after they've heard [what each one lets people see](../first-time-setup/references/costs.md), and go by what they choose. For a private repo, show them this note about its checks too:

  ```bash
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/cost_note.py" show github-checks
  ```

- **`--license`** says what others may do with the code. Ask only when the repo is public: `mit` with `--holder "THEIR NAME"`, `apache-2.0`, or none. Everyone who reads the repo can read that name.

Just before you write the message that asks, get the one idea to explain with it. If it gives none, ask without one.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/next_idea.py" setup --folder path/to/the/app
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" ask setup --folder path/to/the/app --file SETUP.md
```

Show them all of `SETUP.md`, word for word, and wait. Point out that the starter goes onto the main branch without a review, this one time. When they say yes in this chat:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" record setup --folder path/to/the/app --message ID --from chat
```

That one yes covers every step below that's yours. Don't ask again for each. To change something, run `choose` again and ask again. Never edit the page.

Then make the repo, empty, if you can here. If not, they make it at https://github.com/new, with the name and the readers on the page, and nothing ticked.

## 3. Ask which step comes next

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/repo_setup.py" next --repo OWNER/NAME
```

It answers with what's `proven`, the one `step` that comes next, `why`, and what to do `next`. Do that step, and run this again. Go on only when the step is in `proven`. Tell the person each step in a sentence as it's done, and don't list the ones ahead.

If it exits with anything but 0, pass on its reason and stop.

### `Starter`

Clone the repo and check out `main`. Then add the starter, with both of their messages:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/repo_setup.py" starter --folder path/to/the/app --to path/to/the/clone --scope-yes ID --setup-yes ID
```

It takes a minute or two. It never replaces a file, and it refuses a repo that holds an app. If it says something is already there, look at that file with the person. Don't delete it to get past this.

Commit everything it added and push `main`. If GitHub refuses the push, say so and stop. Don't look for a way around it.

### `Checks`

GitHub runs the checks on what you pushed. Wait for them. If one fails, use the `ci-debugging` skill and fix the cause on `main`. Their yes covers that until the first pull request is merged. After that, nothing goes to `main` without one.

### `First pull request`

On a new branch, bring in the plan and Claude's reviewer:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/planning_files.py" copy --from path/to/the/app --to path/to/the/clone
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/install_review.py" path/to/the/clone --app-name "APP NAME" --ci-workflow "CI NAME" --main-branch main
```

A repo that somebody made with the generator by hand has a review of its own, `.github/workflows/code-review.yml`. Take that file out in this same pull request. With both, Claude reviews everything twice, and the other one goes by rules that the pull request itself can change.

`CI NAME` is the first line of `.github/workflows/ci.yml`, without `name:`. Run the app's own checks (`check-all.sh`, in its `scripts` folder) and open the pull request. Start its text from `${CLAUDE_PLUGIN_ROOT}/templates/pull_request.md`, without the line for an issue: the plan now sits beside the code, and every change from now on gets a review.

**If the plan has to stay out,** because others can read the repo and the plan is private, leave `docs/goblin` in its folder and bring only the reviewer. Name that folder each time you ask for the next step, and it goes on without the plan:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/repo_setup.py" next --repo OWNER/NAME --plan-stays path/to/the/app
```

When its checks are green, give them a summary in one paragraph and ask them to press **Merge**, as [the page on that](../first-time-setup/references/first-pull-request.md) says. Nobody reviews this one but them, so don't merge it yourself. That holds even if they said to merge whenever the checks and the review pass: no review can run before its workflow is on the main branch. When they give you that rule, tell them at once that this first one is still theirs. Once it's in, remove the copies that waited:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/planning_files.py" clear --from path/to/the/app --repo OWNER/NAME
```

From here on, the plan in the repo is the one that counts.

### `Reviewer`

Use the `connect-reviewer` skill. It needs a small pull request that stays open: in `CLAUDE.md`, replace the line that says the purpose isn't written down yet with what the app does and who it's for. Once the review passes, merge it. It's the first change that went through everything.

The token takes a computer, so it may have to wait. Then don't open that small pull request yet. Go on to the epic, and say that they press **Merge** themselves until it's connected. Come back to this step on the day they have a computer.

### `Protection`

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/repo_setup.py" protect --repo OWNER/NAME
```

It locks `main`, so that only a pull request with a passed review gets in. If GitHub doesn't let you, walk the person through [the lock by hand](references/protection.md), and run `next` again to see that it's on.

### `Done`

If the proof for `Protection` lists choices, GitHub can't lock this repo. Tell the person that and what the choices are. Keeping it as it is, is a fine one.

Put the app on their list, unless that's done or they said no to it:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/app_status.py" add OWNER/NAME
```

The first app makes a small private repo for that list, so get a yes before you run it the first time. Then tell them what they have now, in a sentence or two, and use the `file-epic` skill.

## Rules

- **Setup ends at the epic, and not at green checks.** Also when you set this repo up by hand, go to `file-epic` next. Write none of the app before its issues are filed.
- **The page and the yes come first.** No repo, file or push before them, however sure the person sounds. "Just set it up" is a yes to a page they've seen, and not to one they haven't.
- **Go by the script, not by what somebody says is done.** It looks at GitHub every time.
- **Accounts, tokens and payments stay theirs.** Never ask for a token, or take one in the chat.
- **Never make a repo public** without their yes to that.
