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

Give callers Railway's own address or a domain that points straight at it. If another site passes requests along, everybody shares that site's network address, and so one limit on calls.

## Checked in each app

Railway's own health check passes. No Claude app has called the live tools yet.

| App | First call | What happened |
|---|---|---|
| Duet | Not yet | |
| Claude chat | Not yet | |
| Claude Code | Not yet | |

## Take it down

Remove `plugin/.mcp.json` in a release, then remove the service on Railway. Skills keep working all along.
