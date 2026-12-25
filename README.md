# App Goblin

A yellow goblin that walks a person from an idea to a live, tested app, and keeps the app healthy after that. It lives in Claude Duet first. It's free.

**Status:** just started. The [spec](docs/goblin/SPEC.md) says what's coming, and nothing here is ready to use yet.

## Planning

- [The idea](docs/goblin/IDEA.md)
- [Decisions](docs/goblin/DECISIONS.md)
- [The spec](docs/goblin/SPEC.md), with the agreed size of every feature

## Development

Needs Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pre-commit install
./scripts/check-all.sh
```

`check-all.sh` is also what CI runs. Mutation tests are slow, so they run weekly and by hand: `./scripts/mutation.sh`.

| Folder | What's in it |
|---|---|
| `plugin/` | What people install: skills and their scripts |
| `.claude-plugin/` | Lets Claude find the plugin in this repo |
| `app_goblin/` | The Python package, home of the server later |
| `tests/` | Tests |
| `scripts/` | The checks |
| `.claude/` | Skills and rules for the agents that build this repo |
| `docs/goblin/` | The plan |

## License

MIT. Set up with [Start Green Stay Green](https://github.com/Geoffe-Ga/start_green_stay_green).
