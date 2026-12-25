# Keep your repos' skills up to date

The skills that App Goblin ships come from [well-worn-tools](https://github.com/Geoffe-Ga/well-worn-tools). This page is for the owner of these repos. It says how a repo gets new versions by itself, and how to make the key for that. Everyone else gets new skills by updating the plugin.

## What happens when a skill changes

- **App Goblin's own copies:** `scripts/skill_drift.py` compares them with the source. It keeps one issue that says what differs, and which command brings them up to date.
- **The copies in [start_green_stay_green](https://github.com/Geoffe-Ga/start_green_stay_green),** the tool that makes each new app's first files, are in that same check. This brings them up to date: `scripts/sync_skills.py --into ../start_green_stay_green/reference`.
- **Your other repos:** each one on [the list](../scripts/skill_updates/repos.json) gets one pull request with the new files. It says what changed. Merge it to take them. Close it to keep what you have, and it won't ask again until the skill changes once more.
- **A skill you changed in a repo** stays as you wrote it. The pull request shows both versions and names each file that needs a decision. You're asked once when the repo goes on the list, and then only when the source changes.

Two jobs on GitHub do this every Monday: `skill-drift.yml` compares the copies at 09:41 UTC, and `skill-updates.yml` offers the new versions at 10:11 UTC. The second doesn't wait for the first. GitHub can start either one later when it's busy.

## Put a repo on the list

Add a line to `scripts/skill_updates/repos.json` in a pull request:

```json
[{"repo": "Geoffe-Ga/example", "skills": ["stay-green", "testing"]}]
```

Only your own public repos can be on it, because the list itself is public. Then lock the repo's main branch and give the key access to it, as below.

## Lock the main branch first

GitHub has no key that may open pull requests and touch only some branches. A key that may write to a branch may write to all of them. So the repo has to refuse, and the updates skip a repo that doesn't.

1. Open `https://github.com/OWNER/NAME/settings/rules`.
2. Press **New ruleset**, then **New branch ruleset**, and give it a name.
3. Set **Enforcement status** to **Active**.
4. Leave **Bypass list** empty. You're on it only if you add yourself, and the key acts as you.
5. Under **Target branches**, press **Add target**, then **Include default branch**.
6. Tick **Require a pull request before merging**, with 0 approvals. You can't approve a pull request that was opened in your own name.
7. Tick **Require status checks to pass**, and add the checks that the repo has.
8. Press **Create**.

From then on nobody can push straight to the main branch, and that includes you.

## Make the key

1. Open https://github.com/settings/personal-access-tokens/new.
2. **Token name:** `skill updates`.
3. **Expiration:** 90 days, or less.
4. **Repository access:** **Only select repositories**, and pick the ones on the list. Leave App Goblin out.
5. **Permissions**, under **Repositories**: **Contents** and **Pull requests**, both **Read and write**. GitHub adds **Metadata** by itself. Add nothing else.
6. Press **Generate token**, and copy it. GitHub shows it once.

Never paste it into a chat, an issue or a file. It goes to one place:

1. Open https://github.com/Geoffe-Ga/app-goblin/settings/environments.
2. Press **New environment**, and call it `skill-updates`.
3. Under **Deployment branches and tags**, choose **Selected branches and tags**, and add `main`. A job on any other branch can't read the key then.
4. Under **Environment secrets**, press **Add environment secret**. Call it `SKILL_UPDATES_TOKEN`, and paste the key.

## What the key can and can't do

| It can | It can't |
|---|---|
| Read the repos you picked | Reach any other repo |
| Make a branch there and open a pull request | Push to a main branch that's locked as above |
| Merge a pull request once its required checks pass | Change a workflow, a setting or a secret |

App Goblin's script never merges anything. The key could, though, and that's why **Require status checks to pass** matters: without it, whoever holds the key could merge what they opened. The updates don't look whether you ticked it. They only make sure that nothing reaches the main branch without a pull request.

## Replace the key

GitHub sends you a mail before it runs out. When it does, or whenever you want to:

1. Open https://github.com/settings/personal-access-tokens, and press `skill updates`.
2. Press **Regenerate token**. The old one stops working at once.
3. Paste the new one over `SKILL_UPDATES_TOKEN` in the environment.

If someone else may have seen it, press **Delete** instead of waiting, then make a new one.

**To stop the updates,** empty the list, and delete the key on the same page.

## Try it first

This only looks, and changes nothing. It takes any key of yours that can read the repos:

```bash
export PYTHONPATH=plugin/scripts:scripts
python3 -m skill_updates.open_updates
```

It was written on December 25, 2026. GitHub renames its buttons now and then. If one isn't there, go by GitHub's pages on [rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository) and [environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).
