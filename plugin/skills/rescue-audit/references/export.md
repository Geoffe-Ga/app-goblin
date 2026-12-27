# Get the code out

Many half-built apps live inside the tool that made them. This page gets a copy into the person's own hands, with buttons and no terminal. The app stays where it is and keeps running, because a copy changes nothing.

Give one step at a time, and wait until they've done it. They press the buttons. Never ask for their password to the builder, and never sign in as them.

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

## Pick the way

1. **There's a repo already.** Ask who owns it. If it's theirs, use it. If a helper owns it, ask the helper to transfer it: on GitHub that's **Settings**, then **Transfer ownership** at the bottom. A transfer keeps the history, and a copy of the files doesn't. If the helper doesn't answer, get the code from the builder instead, in one of the ways below.
2. **The builder can send the code to GitHub.** This is the best way, because GitHub then gets every later change too.
3. **The builder can only give a ZIP file,** or the code is on someone's computer. Use the ZIP.
4. **The builder gives no code at all.** Make the map by hand.

## Where the buttons are

Checked on the builders' own help pages on December 24, 2026. Menus move, so if a button isn't there, look it up on the builder's help page before you guess.

| Builder | To GitHub | As a ZIP file | The information people put in |
|---|---|---|---|
| Lovable | **Project settings**, **Git**, **GitHub**, **Connect** | **Project settings**, **Git**, **Download codebase**. Paid plans only | **More**, **Database**, **Manage**, **Settings**, **Export data** |
| Bolt | The GitHub icon at the top right | The project's title at the top left, then **Download** | The database icon, a table, select every row, **Export** |
| Replit | **Tools**, then **Git** | The three dots above the list of files, then **Download as zip** | **Database**, **Production Database**, **My Data**, a table, its three dots, **Export all to .csv** |
| v0 | The project's three dots, **Settings**, **GitHub**, **Connect** | Not on its help pages. Use GitHub | It's with the database the app uses |
| Base44 | **More actions**, **Git connection**. Needs a Builder plan | **More actions**, **Export project as ZIP**. Needs a Builder plan | **Data** in the dashboard, one table at a time |
| Bubble | Not possible | Not possible | **Data**, **App data**, a type, **Export** |

- **Another builder:** search its own help pages for "GitHub" and "export". Go by those pages and not by what you remember.
- **It needs a paid plan:** say so, and what the free way is if there's one. Paying is their choice.
- **The builder already sends the code to a helper's GitHub:** connecting the person's own account in its place usually ends that link, and the helper can notice. Say both, and wait for a yes. A ZIP file leaves the link alone.
- **Code from Base44 still needs Base44** for its data and sign-ins. It's worth having for the map and the backup, and it doesn't move the app.
- **The information isn't in the code.** Ask for it now, while they're in the right place. The backup needs a file for each table.

## Send it to GitHub

1. No GitHub account yet? They make one at github.com. It's free. It has to be their own and not a helper's, or the same trouble starts again.
2. They press the builder's GitHub button and choose **their own account** as the owner.
3. They open the new repo on github.com. Next to its name it should say **Private**. If it says Public, they change it now: **Settings**, then **Change visibility** at the bottom.
4. Ask for the repo's name, like `ana/kiln-club`. If you have a tool that adds a repo to this session, use it. Then clone the repo, with its whole history.

## Bring it as a ZIP file

1. They download the ZIP and attach it here. If it's too big to attach, use GitHub.
2. Unpack it into a new, empty folder. Don't run or install anything that's in it.

```bash
python3 -m zipfile -e kiln-club.zip path/to/a/new/folder
```

3. Go on with the map and the backup. They can work from this folder.
4. Then give the code a home. They open github.com/new, type a name, choose **Private**, and press **Create repository**. Add it to this session. Then run `git init` in the folder and commit the files as they are.
5. Before you push, look for people's information in the files yourself, like names in a `.sql` or `.csv` file. No check finds that for you. If there's any, don't push: say what you found, and ask.
6. Then run the key check:

```bash
python3 "PLUGIN_FOLDER/scripts/safety.py" secrets --repo path/to/a/new/folder
```

If it stops only at a settings file like `.env`, add its name to `.git/info/exclude`, and take it out of the commit itself with `git rm --cached` and `git commit --amend`. A second commit wouldn't help, because a push sends the first one too. The file stays in the folder as it was. Then check again.

If it finds a key in the code itself, don't push yet. A push would keep the key in the history for good. The code stays in its folder and in the backup until the repair has replaced the key. Tell the person that, and which file it's in.

## Make the map by hand

No code doesn't mean no map. Ask them to open the builder and tell you, or send a picture of, each of these. Pictures can show keys and people's details, so ask them to cover those first.

- The list of pages, and the app's address
- The list of data types or tables
- The list of plugins, connections and outside services
- The names of the settings that hold keys, never what's in them

Save it as `MAP.md` in the waiting folder, with the parts that the script writes. Leave no part out. If nothing is known, say so.

```markdown
# What this app is made of

This comes from what its owner showed on December 24, 2026, and not from code.

## Repos

None. The builder doesn't give out the code.

## Live sites

- https://kiln-club.example

## Databases

- The builder's own, with the types Member, Class and Booking

## Keys

- Payment key, in the payment plugin's settings

## Packages

Not known.

## Outside services

- The payment plugin

## Not looked at

- The code. The builder doesn't show it
- Who can read each type. Only the builder's privacy settings say
```

## When it's out

Say in a sentence where the copy is, that it's private, and that the app itself hasn't changed. Then go on with the map.
