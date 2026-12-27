# Looking back

At the launch the person wrote down what would make the app worth more of their time, and picked a day. This page is for that day. A reminder brings you here, or the note that `where_was_i.py` gives.

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

## Ask

In a clone of the app's repo, with the newest main branch:

```bash
python3 "PLUGIN_FOLDER/scripts/check_back.py" ask --folder PATH_TO_REPO
```

It prints their own words and one question. Pass that on as it is. If it ends with code 3, the day hasn't come yet, so ask nothing. Where the person is, it can be a day earlier or later than on this machine. Then add `--today` with their date.

They decide by what they see in real use, and not by how much work went in. If they ask what you think, compare what they wrote with what happened, and say what you don't know. Don't push for more building.

## Keep the answer

Only their own message in chat counts:

```bash
python3 "PLUGIN_FOLDER/scripts/check_back.py" answer keep-going --folder PATH_TO_REPO --message ID --from chat
```

The other two are `leave-it` and `shut-it-down`. Send the file in a pull request, which the person merges, because it changes their plan's folder.

## What each answer means

- **Keep going:** ask what they want next. It gets planned from the decision sheet on, like any new feature.
- **Leave it as it is:** nothing new gets built. The app stays online, and it goes on costing what it costs. The scans go on, so a hole still gets fixed after a yes.
- **Shut it down:** pause the app with the `app-status` skill first. Then tell the person what goes away for good, and that the people who use the app should hear of it before it's gone. Offer them a copy of what's saved. Taking the app offline and ending the bill are the person's own steps, on Railway. Never delete the app, its database or its repo for them.

After the first two, offer to pick another day, the same way as [at the launch](launch.md).
