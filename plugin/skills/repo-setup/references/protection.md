# Lock the main branch by hand

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

Use this when `repo_setup.py protect` says that GitHub doesn't let this session change the repo's settings. It takes the person about two minutes. Give them one step at a time, and say first what it does: from then on, GitHub refuses any change to the main branch that has no passed review, whoever makes it.

Do it only after the reviewer is connected. Before that, no review can pass, so nothing could be merged.

1. Open `https://github.com/OWNER/NAME/settings/rules`.
2. Press **New ruleset**, then **New branch ruleset**.
3. Under **Ruleset Name**, write `App Goblin: main branch`.
4. Set **Enforcement status** to **Active**.
5. Under **Target branches**, press **Add target**, then **Include default branch**.
6. Leave **Restrict deletions** and **Block force pushes** ticked.
7. Tick **Require a pull request before merging**. Leave the number of approvals at 0. The person can't approve a pull request that was opened in their own name.
8. Tick **Require status checks to pass**. Press **Add checks**, write `Claude review`, and pick it.
9. Press **Create**.

Then look for yourself:

```bash
python3 "PLUGIN_FOLDER/scripts/repo_setup.py" next --repo OWNER/NAME
```

`Protection` is in `proven` when it worked. If it isn't, the usual reasons are that the ruleset isn't **Active**, or that step 8 has no check in it.

**If GitHub says that the rules won't be enforced,** the repo is private and on a free plan. Show the choices that `next` lists, and let the person choose. All of them are fine.

**To undo it,** open the same page, press the ruleset's name, and set **Enforcement status** to **Disabled**.

GitHub's page about this is https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository, read 2026-12-23. If a button has another name now, go by that page.
