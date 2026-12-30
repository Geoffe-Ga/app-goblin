# The board of drains

A signed-in page and a chat card that show how fast each repo's open issues are going down, in 4-hour steps, and which drains wait on the person. The page is at `geoffe-gallinger.com/workshop/app-goblin/dashboard/`.

It's a service of its own, in [`drain_board/`](../drain_board). [The public server](server.md) has no sign-in and stores nothing about anybody, and this board doesn't change that.

## Only the repos on the list

- The list starts empty. Only the person adds a repo to it, or takes one off, on the signed-in page.
- `drain_report` refuses a whole report that names any other repo, and stores none of it.
- The owner can name first repos when the service is set up (`DRAIN_BOARD_FIRST_REPOS`). They go on the first account's list, once, so the owner signs in before inviting anybody else. Taken off, they stay off, and changing the setting later adds nothing.
- An assistant can read the list and send counts. It can't change the list: that takes the scope `drain:repos`, which the account service gives to the page alone.
- Removing a repo deletes its counts and questions at once.

## How the numbers get there

1. Each hour the person's own Duet asks for the list (`drain_list_repos`). Each repo comes with the moment to count from.
2. It runs [`counts.py`](../drain_board/counts.py), which asks GitHub's search when the listed repos' issues were filed and closed. It sees what the person's own GitHub connection sees. The board has no GitHub access. The script stands alone, so the scheduled check that runs it carries a copy in its own instructions. Each report names the version of the copy that made it. When that's older than the board's own, `drain_report` still saves the counts and answers that the check needs the newer copy. A change to the script raises its `VERSION`, and a test holds that. Setting that check up is the person's choice, and until it runs the board stays empty.
3. It adds the questions that wait on the person, with a link that opens each one in Duet, and sends it all with `drain_report`.

The script leaves a repo that GitHub can't find, or won't show, out of `report` and names it in `unseen`. Any other refusal stops it with an error, and nothing is sent. When every listed repo is unseen, `report` is empty and `drain_report` refuses it. So the check sends nothing then, tells the person which repos it couldn't see, and the board keeps its last counts.

The past is exact because GitHub remembers when each issue was filed and closed. The page works back from today's open count. An issue that was closed, reopened and closed again counts at its last closing. Most checks count only the last few hours, and the first one of each day (in UTC) counts the last 15 days again, so a reopened issue is put right by then. Pull requests don't count, and neither do issues with the label `epic`.

GitHub's search returns 1,000 results at most, so the script splits a busy stretch down to one second. If more than that were filed or closed in a single second, it sends the 1,000 and prints a warning that the count is too low.

## What it keeps

For each account: the repos on its list, how many issues each has open, how many were filed and closed in each hour of the last 35 days, and the open questions with their links. No issue titles, no code and no GitHub token. Questions are replaced at each report. It logs no request, token or repo name.

## Tools

| Tool | Scope | Who calls it |
|---|---|---|
| `drain_show_dashboard` | `drain:read` | An assistant: the card, with the three busiest repos |
| `drain_list_repos` | `drain:read` | The hourly check |
| `drain_report` | `drain:write` | The hourly check |
| `drain_show_history` | `drain:read` | The page only |
| `drain_add_repo`, `drain_remove_repo` | `drain:repos` | The page only |

## The page

`drain_board/page.html` is an exact copy of `workshop-dashboard/drains/drain-dashboard.html` in Geoffe-Ga/geoffe-gallinger, and nothing here changes it. The build writes the page's own hash into it, and a test here checks that, so a slip in the copy is noticed. It doesn't prove where the page came from: somebody could edit it and work the hash out again. Change it there, build it and copy it here.

## Run it

| Setting | Value |
|---|---|
| Dockerfile | `Dockerfile.drains` |
| Healthcheck path | `/healthz` |
| Watch paths | `/drain_board/**`, `/requirements.txt`, `/Dockerfile.drains` |
| Replicas | 1, because the data is one SQLite file |
| A volume | Mounted at `/data` |
| Public address | None. Calls come through the Workshop's ingress on the private network |
| `CLERK_ISSUER` | The Workshop's sign-in service |
| `CREEKMASONS_PRIVATE_ORIGIN` | The address of the account service that people sign in with, and never its staging copy |
| `WORKSHOP_SERVICE_KEY` | The same value as the account service's `CREEKMASONS_DRAIN_SERVICE_KEY` |
| `DRAIN_BOARD_FIRST_REPOS` | Optional: `owner/repo` names, with commas or spaces between them |

Without its settings it doesn't start. There's no backup: a lost file means adding the repos again, and the next check rebuilds the last 15 days of counts from GitHub.

## Take it down

Turn it off at the ingress, then remove the service and its volume. Nothing else in App Goblin needs it.
