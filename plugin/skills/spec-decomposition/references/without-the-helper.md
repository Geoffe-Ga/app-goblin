# The same steps without the helper

Use these where App Goblin's helper isn't installed. They need GitHub's own command line tool, `gh`, signed in. Every one goes through `gh api`, so they also work in cloud sessions that refuse the tool's other commands.

If a command fails, pass on its reason and stop. A list you couldn't read isn't an empty one.

## Look for issues from an earlier run

The helper does this by itself. Here you have to look before you file, or a second run files everything twice:

```bash
gh api --paginate 'repos/OWNER/REPO/issues?state=all&per_page=100' \
  --jq '.[] | select(.pull_request | not) | "#\(.number) \(.state) \(.title) \([.labels[].name])"'
```

GitHub lists pull requests as issues too, so the filter drops them.

## Step 8: Create a missing label

```bash
gh api --paginate 'repos/OWNER/REPO/labels?per_page=100' --jq '.[].name'
gh api repos/OWNER/REPO/labels -f name=epic -f color=5319e7 -f description="Tracks a workstream from a spec"
```

## Step 8: File the epic, and then each child

```bash
gh api repos/OWNER/REPO/issues \
  -f title="epic: Auth" \
  -F body=@git-issues/EPIC_01_auth.md \
  -f 'labels[]=epic' -f 'labels[]=epic:auth' \
  --jq '.number, .id'
```

`-F body=@FILE` reads the text from a file. `-f` would send the file's name instead. Keep the `id` as well as the number, because the next step needs it.

## Step 8: Link a child to its epic

```bash
gh api repos/OWNER/REPO/issues/EPIC_NUMBER/sub_issues -F sub_issue_id=CHILD_ID
```

Do it once for each child, in the order to build them. If GitHub answers 404, this repo has no sub-issues: list the children in the epic's text as `- [ ] #123`, one to a line, and put the text in place:

```bash
gh api -X PATCH repos/OWNER/REPO/issues/EPIC_NUMBER -F body=@git-issues/EPIC_01_auth.md --jq .html_url
```
