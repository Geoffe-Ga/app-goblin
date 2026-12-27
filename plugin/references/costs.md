# What costs money

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

App Goblin is free. These are the things on the path that other companies charge for. Show the person the note for each one just before they reach it, and wait for them. Opening an account, adding a card and paying are always theirs.

```bash
python3 "PLUGIN_FOLDER/scripts/cost_note.py" show railway
```

The script refuses a price that was read more than 90 days ago. Read its page again then, and tell the person what it says now. Prices are in US dollars. The line about each month is what the scope's forecast counts with.

## Claude (`claude`)

- **What it costs:** Pro is $20 a month, or $200 for a year paid at once. Tax comes on top. The free plan can't build with App Goblin, because it has no Claude Code.
- **Who charges it:** Anthropic. If the person subscribed in the iPhone or Android app, Apple or Google does.
- **How to stop it:** In Claude, open Settings, then Billing, and press Cancel. Do it at least 24 hours before the next billing date. The plan lasts until the end of the time that's paid. A plan bought on a phone is cancelled on that phone.
- **Good to know:** App Goblin can't read how much of the plan is used, so it can't say exactly what a build will use or has used. The person can see it in Settings, then Usage. At the limit, work waits until it resets. With usage credits turned on there, work goes on and costs extra.
- **Read:** 2026-12-25 at https://claude.com/pricing
- **Read:** 2026-12-25 at https://support.claude.com/en/articles/8325617-cancel-your-pro-max-or-ultra-subscription
- **Read:** 2026-12-25 at https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-max-or-ultra-plan

## Checks on a private project (`github-checks`)

- **What it costs:** Nothing for a public project. A private one on GitHub's free plan gets $12 of checks a month, which is about 2,000 minutes on the usual Linux machine. After that a minute costs $0.006, and only if the person has added a card.
- **Who charges it:** GitHub.
- **How to stop it:** With no card on GitHub, there's nothing to stop: checks wait for the next month. With a card, open GitHub's Settings, then Billing, then Budgets and alerts, and make a budget for Actions that stops usage at its limit.
- **Good to know:** While checks are stopped, nothing can merge by itself.
- **Read:** 2026-12-23 at https://docs.github.com/en/billing/concepts/product-billing/github-actions
- **Read:** 2026-12-15 at https://docs.github.com/en/billing/how-tos/set-up-budgets

## Keeping an app online (`railway`)

- **What it costs:** Railway's Hobby plan is $5 a month, and that covers the first $5 of what the app uses. Anything over that is added to the bill.
- **Who charges it:** Railway.
- **How to stop it:** In Railway, open Billing, find Active Plan and press Cancel Plan. The app goes offline. A last bill can still come for what it used that month.
- **Good to know:** Railway's free plan needs no card, but the app sleeps when nobody uses it, and stops once it has used $5 in a month. On a paid plan, the Usage page can send an email at an amount the person picks. It can also set a hard limit of $10 or more. That one is for the whole workspace and never for one app: when it's reached, everything in there goes offline.
- **Adds each month:** $5 to $10. The plan is $5, and a small app stays under what that covers. One that keeps a whole GB of memory busy uses $10.
- **Read:** 2026-12-24 at https://docs.railway.com/pricing/plans.md
- **Read:** 2026-12-25 at https://docs.railway.com/pricing/faqs
- **Read:** 2026-12-25 at https://docs.railway.com/pricing/free-plan
- **Read:** 2026-12-24 at https://docs.railway.com/pricing/cost-control
- **Read:** 2026-12-24 at https://railway.com/features/usage-limits

## A database (`database`)

- **What it costs:** An app that has to remember something needs one. Railway charges for what it uses: $10 a month for each GB of memory, $20 for each processor it keeps busy and $0.15 for each GB of data. The first $5 of the Hobby plan covers the app and its database together, and in Railway's own examples a small app with a database stays within that.
- **Who charges it:** Railway, on the same bill as the app.
- **How to stop it:** Save a copy of the data first, because it can't come back. Then delete the database in the app's project on Railway.
- **Good to know:** A database costs about as much when nobody uses the app, because it stays on.
- **Adds each month:** $0 to $5. It's nothing extra while the app and the database together stay under $5. One that keeps half a GB of memory busy uses $5 by itself.
- **Read:** 2026-12-24 at https://railway.com/pricing.md
- **Read:** 2026-12-24 at https://docs.railway.com/pricing/understanding-your-bill
