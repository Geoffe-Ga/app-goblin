# The GitHub steps

GitHub keeps every version of the app's code, and runs its checks. Give the person one section at a time, in your own words. Everything here is theirs to press: making the account, accepting GitHub's terms, connecting Claude and installing the app. Never do it for them, and never ask for their password or a code they were sent.

Pages change. If they see something else, ask what's on the screen and go by that. Don't insist on a button that isn't there.

## Make a GitHub account

Skip this if they have one. An old one is fine.

- **What they'll see:** At https://github.com/signup, a form for an email address, a password and a username, and a button to go on with Google instead. Then a page that asks them to confirm the address.
- **What to press:** They fill in the form, read GitHub's terms and decide whether to accept them. Then they open the mail from GitHub and confirm the address. Without that, GitHub won't let them make a repo.
- **How you check it:** You can't see an account by itself. The next section shows it, so ask whether they can sign in at https://github.com, and go on.

Tell them that the username is public and stays on their work, so it needn't be their name. GitHub strongly recommends a second step at sign-in, like a code from an app. It's in GitHub's **Settings**, under **Password and authentication**. They need the recovery codes it gives them if they lose their phone.

## Connect GitHub to Claude

This lets Claude act on GitHub as them. By itself it doesn't open a private repo.

- **What they'll see:** At https://claude.ai/connect-github, Claude sends them to GitHub, and GitHub asks whether Claude may use their account. If that page doesn't open, https://claude.ai/code asks the same.
- **What to press:** They check that GitHub shows the right account, then press the button that authorizes Claude. If Claude then offers to install its app, that's the next section.
- **How you check it:** Run `setup_status.py` again. `GitHub account` moves into `proven`, with their username. If it doesn't, a new chat may be needed to pick up the connection.

On a Team or Enterprise plan, an owner of their Claude organization has to turn the GitHub connector on first. If they see a message that access is required and no button, that's why.

## Install the Claude GitHub App

This lets Claude into the repos they choose, private ones included.

- **What they'll see:** At https://github.com/apps/claude/installations/new, GitHub asks where to install it, which repos it may use, and lists what it may do there.
- **What to press:** They pick their own account, choose the repos, read the list and press **Install**.
  - **Only select repositories** is the narrower choice. It fits an account that already holds other work.
  - **All repositories** covers every repo they have now and make later. On a new account with no repos it's the simple one, because there's nothing to select yet.
- **How you check it:** Run `setup_status.py` again, with `--repo OWNER/NAME` as soon as there's a repo. In Duet that's the only way to see it. For a public repo it can't tell, so a missing proof there isn't a failed install. Your first pull request shows it.

If the repo is out of reach after that, the app is usually installed without it. At https://github.com/settings/installations they press **Configure** beside Claude, add the repo under **Repository access**, and press **Save**. They can also narrow the choice, pause the app or uninstall it there.

A repo that belongs to an organization needs an owner of it to approve the install. GitHub sends that owner a request, and nothing works there until they answer.

## Where this was read

- **Read:** 2026-12-07 at https://docs.github.com/en/account-and-profile/how-tos/account-management/creating-an-account-on-github
- **Read:** 2026-12-25 at https://code.claude.com/docs/en/web-quickstart.md
- **Read:** 2026-12-25 at https://code.claude.com/docs/en/claude-projects.md
- **Read:** 2026-10-27 at https://docs.github.com/en/enterprise-cloud@latest/apps/using-github-apps/installing-a-github-app-from-a-third-party
- **Read:** 2026-10-15 at https://docs.github.com/en/apps/using-github-apps/reviewing-and-modifying-installed-github-apps
