# The server

A small MCP server that works beside the plugin. It answers two questions and does nothing else.

| Tool | Answers |
|---|---|
| `current_version` | Which version of App Goblin is current |
| `next_step` | Which step a new app is on, and the fact that puts it there |

The plugin never needs it. If it's down, every skill still works.

Its address is in [`plugin/.mcp.json`](../plugin/.mcp.json) and nowhere else, so a move changes one line and goes out with a release. Claude connects to it when the plugin is added, or offers it among the plugin's connectors.

## What it keeps

By default, nothing. There's no sign-in and no access log. To limit how fast one caller can ask, it holds network addresses in memory. It drops each one at the next call after a quiet minute, and all of them when it stops.

If the owner turns counting on, it also keeps how often each tool was called: a tool, a version, a day and a number. [The privacy page](privacy.md) says what that means for people. `APP_GOBLIN_COUNTS` names the file, and without it nothing is counted. A line goes away at the first call after 365 days.

To read the counts, run this where the server runs:

```bash
python -m app_goblin.counts
```

## Run it on your computer

```bash
python3 -m pip install -r requirements.txt
uvicorn --factory app_goblin.server:create_app --no-access-log
```

The tools are at `http://localhost:8000/mcp`, and `http://localhost:8000/health` says `{"status": "ok"}`. To try it in Claude Code:

```bash
claude mcp add --transport http app-goblin http://localhost:8000/mcp
```

Or run the container that goes online:

```bash
docker build -t app-goblin-server .
docker run --rm -p 8000:8000 app-goblin-server
```

## Put it on Railway

Railway builds the `Dockerfile` it finds in the repo. The rest is set on the service:

| Setting | Value | Why |
|---|---|---|
| Healthcheck path | `/health` | A broken build never replaces a working one |
| Watch paths | `/app_goblin/**`, `/requirements.txt`, `/Dockerfile` | A change to the plugin doesn't restart the server |
| `APP_GOBLIN_BEHIND_EDGE` variable | `1` | Callers are told apart by the address that Railway's edge writes. Leave it out anywhere without such an edge, because callers could then make addresses up |
| Replicas | 1 | The limit on calls is counted in one process's memory |

To count calls there, the service also needs these three. Leave out all of them to keep nothing:

| Setting | Value | Why |
|---|---|---|
| A volume | Mounted at `/data` | Without one, the counts go away with each new version |
| `APP_GOBLIN_COUNTS` variable | `/data/calls.db` | Turns counting on |
| `RAILWAY_RUN_UID` variable | `0` | Railway gives a volume to the root user, so the server has to run as root to write to it |

There's no settings file in the repo. Railway has retired `railway.toml`: new services can't use it, and it stops being read on January 1, 2027.

## Pass calls along from another site

The plugin uses such a site: geoffe-gallinger.com, the owner's own. So everyone who uses the plugin comes in this way, and only someone who types in Railway's address goes straight to it.

Everybody who comes through a site that passes calls along arrives from that site's network address, so the site has to say whose call it is. It puts the person's own address in the `X-App-Goblin-Caller` header, and writes over anything the person sent there.

| Limit | Calls a minute |
|---|---|
| Through the site: each person, by the address in that header | 60 |
| Through the site: everybody together, for each address the site calls from | 600 |
| Straight to Railway: each caller, by the address that Railway's edge writes | 60 |

There's no key between the site and the server, so anyone who calls Railway's address can write that header too. It gets them little. Inventing people takes them to the second limit and no further, and naming a real person doesn't touch that person's own 60.

## Checked in each app

Railway's own health check passes, and Duet has called both live tools.

| App | First call | What happened |
|---|---|---|
| Duet, in a chat | December 26, 2026 | `current_version` gave 0.2.0. `next_step` gave "Idea" for an empty state, and "Build" with the plan done and issues open |
| Duet, in a task | December 30, 2026 | In a task that started after the plugin was added, `current_version` gave 0.2.2 and `next_step` gave "Epic" for a scoped app with no issues |
| Claude chat | Not yet | |
| Claude Code | Not yet | |

**In a Duet task, the tools work and the address doesn't.** Duet makes the call from the plugin's connection, outside the task's computer. So a task that started after the plugin was added can use both tools. A command that the task runs itself, like `curl`, goes through the task's own network settings, and those refused the address on December 26 and again on December 30, 2026. A script or skill must never call the address that way. [A test](../tests/server/test_without_server.py) holds that none names it.

## Take it down

Remove `plugin/.mcp.json` in a release, then remove the service on Railway. Skills keep working all along.
