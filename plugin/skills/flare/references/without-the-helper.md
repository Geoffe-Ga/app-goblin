# The same steps without the helper

Use these where App Goblin's helper isn't installed. They need GitHub's own command line tool, `gh`, signed in. Every one goes through `gh api`, so they also work in cloud sessions that refuse the tool's other commands.

If a command fails, pass on its reason and stop. A list you couldn't read isn't an empty one.

## Step 2: Look for the same report

```bash
gh api --paginate 'repos/OWNER/REPO/issues?state=all&per_page=100' \
  --jq '.[] | select(.pull_request | not) | "#\(.number) \(.state) \(.title) \([.labels[].name])"'
gh api repos/OWNER/REPO/issues/NUMBER --jq .body
gh api repos/OWNER/REPO/issues/NUMBER/comments -F body=@FILE --jq .html_url
```

The last one adds fresh evidence to an issue that's already there. `-F body=@FILE` reads the text from a file. `-f` would send the file's name instead.

## Step 5: Create a missing label

```bash
gh api --paginate 'repos/OWNER/REPO/labels?per_page=100' --jq '.[].name'
gh api repos/OWNER/REPO/labels -f name=P1 -f color=d93f0b -f description="A main flow is broken"
```

## Step 6: File it

```bash
gh api repos/OWNER/REPO/issues -f title="type(scope): specific, searchable title" \
  -F body=@/tmp/flare-issue.md \
  -f 'labels[]=bug' -f 'labels[]=P1' -f 'labels[]=agent-ready' \
  --jq '.number, .html_url'
gh api -X PATCH repos/OWNER/REPO/issues/EPIC -F body=@/tmp/flare-epic.md --jq .html_url
```

The second one puts the sub-issues' numbers in an epic's body.
