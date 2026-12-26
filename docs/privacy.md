# Privacy

App Goblin is a plugin that works inside your own Claude account, and a small server that answers two questions. This page says what each of them keeps.

## The plugin keeps nothing for us

The plugin's skills and scripts run in your Claude session. They work with your GitHub and with the services you connect. Your ideas, your plans and your code go into your own repos, and none of it is sent to us. The list of your apps is in a private repo in your own GitHub account.

Claude, GitHub and the place where your app is hosted each have a privacy policy of their own.

## The server keeps a count

The server says which version of App Goblin is current (`current_version`) and which step an app is on (`next_step`). There's no sign-in.

**What it stores:** how often each of the two was asked. Each line is a tool, a version, a day and a number, like this:

| Tool | Version | Day | Number |
|---|---|---|---|
| `next_step` | 0.1.0 | 2026-01-02 | 14 |

**What it doesn't store:** who asked, from where or at what time, anything about your app, or any words you or Claude sent.

**How long:** a line stays for 365 days, and goes away at the first call after that.

**Your network address:** the server holds it in memory so that one caller can't slow down everybody else. It drops it at the first call after you've been quiet for a minute, and never writes it down. In Claude's apps it's usually an address of Claude's. In Claude Code it's your computer's. The call goes through geoffe-gallinger.com, the owner's site, which passes your address along for that one purpose. Cloudflare, which hosts the site, sees each call on its way. Railway, which hosts the server, keeps a log of requests of its own for a while.

**Why:** to see whether anybody uses App Goblin, and which version.

## Questions

Ask in [an issue on GitHub](https://github.com/Geoffe-Ga/app-goblin/issues/new). Everybody can read it, so leave out anything private.
