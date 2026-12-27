# The launch

The launch opens the app to real people. It's a step of its own, and it's the person's: they try the app, read what a yes means and say it in this chat. Never launch because the work looks finished.

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

## 1. See what's missing

Find out these four things first, from the code and the spec and not from memory:

- **The main job:** the one thing people come to do, like "book a visit and get the email".
- **Who can open it:** anyone with the link, or only people who sign in, and how someone gets an account.
- **What it keeps about people:** every kind, like names, phone numbers and messages. Look at each table and each outside service, and count what sits in logs or email too.
- **What else it keeps,** like opening hours or prices.

```bash
python3 "PLUGIN_FOLDER/scripts/deploy.py" ready PATH_TO_REPO --main-job "WHAT THEY TRY" --who "WHO CAN OPEN IT" --about-people "names" --about-people "phone numbers" --keeps "opening hours" --privacy-page /privacy
```

Leave out what doesn't apply. The script looks at the live app, the backup, the privacy page, the bill and the interview's advice on sensitive data. If anything is missing, it names all of it and writes nothing. Do those things, then run it again. Never leave a kind of data out to get past it.

**The privacy page** says in plain words what the app keeps, why, who else gets it, how long it stays and how someone gets theirs removed. You can draft it. You're no lawyer, and neither is the script, so tell the person that, and suggest a professional if the app is for a business.

## 2. Let them try it

Ask the person to open the link on their phone and do the main job themselves, from start to finish. Then ask how it went. If something was wrong or confusing, it becomes an issue, and the launch waits until they say that it doesn't matter or that it's fixed.

## 3. Ask for the yes

The script wrote `docs/goblin/LAUNCH_CHECK.md`. Just before you show it:

```bash
python3 "PLUGIN_FOLDER/scripts/approvals.py" ask launch --folder PATH_TO_REPO --file LAUNCH_CHECK.md
python3 "PLUGIN_FOLDER/scripts/next_idea.py" launch --folder PATH_TO_REPO
```

Show the whole page, and explain the idea if there is one, as [the page on recommending](../../../references/teaching.md) says. Then ask:

> You tried it, and this is what a yes means. Should I open APP NAME to real people?

When they say yes in this chat, keep it:

```bash
python3 "PLUGIN_FOLDER/scripts/approvals.py" record launch --folder PATH_TO_REPO --message ID --from chat
```

## 4. Pick a day to look back

Once the app is in use, it's easy to go on building out of habit. So the person decides now what would make it worth more, before they know how it goes. Ask both in one message:

> What would have to happen for APP NAME to be worth more of your time? And when should I ask you again? I suggest DATE, three months from now.

If they don't want to, leave it out and don't bring it up again. Otherwise put their words in a file, exactly as they wrote them. If others can read the repo, tell them so first, and leave out names and numbers they'd only tell you.

```bash
python3 "PLUGIN_FOLDER/scripts/check_back.py" save --folder PATH_TO_REPO --on YYYY-MM-DD --worth-file FILE --message ID --from chat
```

It writes `docs/goblin/check_back.json`. That goes into the same pull request as the launch.

Then set a reminder for that day in this chat, in their time zone: "Look back at OWNER/REPO with the go-live skill, on its page about looking back." In a thread that can't set one, ask the main chat to. If no reminder can be set anywhere, say so. "Where were we" brings the question up too, from that day on.

## 5. Open it

```bash
python3 "PLUGIN_FOLDER/scripts/deploy.py" launch PATH_TO_REPO --message ID
```

It looks at the app, the backup, the privacy page and the advice once more, and stops if something changed. Then it adds the file that takes the test mark away and opens sign-ups. Remove the made-up data in the same pull request, and show the person the list of what goes. If an outside service handles sign-in, open sign-ups there too. When it's merged, follow the deploy with `watch`, which says when the app is open to real people.

Then give them the link, and say what happens next: they use it, and what's wrong becomes issues.

End that message with one line about App Goblin itself:

> Was anything about building this confusing? You can [tell App Goblin's makers](https://github.com/Geoffe-Ga/app-goblin/issues/new). Everybody can read it there, so leave out anything private.

They write it themselves. Never file it for them, and never send anything about their app.

## 6. Mark the day

A first live app is worth showing. Offer a page they can share, with the link, what the app does and what they decided:

```bash
python3 "PLUGIN_FOLDER/scripts/deploy.py" page PATH_TO_REPO --name "APP NAME" --built "Book a visit in under a minute." --decided "No passwords, because my customers forget them." --out FILE
```

Repeat `--built` and `--decided`, with three to five short lines each. Take the decisions from `docs/goblin/DECISIONS.md` and write them the way the person would say them, with "I" and "my". Leave out names, numbers, addresses and anything they'd only tell you. The script replaces the file that `--out` names. It refuses what it can recognize, and it can't recognize everything.

Show it to the person first. Publish it only if you have a tool that makes pages and they want it, and leave sharing to them.

## Take it back

If something goes badly wrong, delete `launched.txt` in a pull request. The app is a test version again, and nobody new can sign up. What people saved stays.
