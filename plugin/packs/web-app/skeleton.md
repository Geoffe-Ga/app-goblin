# The first skeleton of a web app

The first issue of the epic builds this: the smallest app that goes the whole way, from a page to the server and back. Later issues replace its made-up parts one at a time, so there's always something to open.

## What it holds

| Part | In the skeleton |
|---|---|
| Page, in TypeScript | One page with the app's name and its main button. Pressing it asks the server and shows the answer. |
| Server, in Python | One address that answers the button, and `/health`, which says that the server is up. |
| Storage, if the app keeps anything | One made-up record, saved and read back. |
| Tests | One for the page, one for the server, and one that goes from the button to the answer. |

Repo setup made the folders, the checks and the first test files. Build inside them.

## Which packages

DECISIONS.md names them. Where it doesn't, use FastAPI for the server, and Vite with plain TypeScript for the page. Check each one before you add it, as [words from outside](../../references/outside-words.md) says.

## What stays made up

Everything else. Give it a fixed answer, and a name in the code that says so, like `made_up_openings`. Leave out sign-in, payments, real people's data and any styling past readable text.

## Done means

- `./scripts/check-all.sh` passes, and CI is green on the same commit.
- Pressing the button in a browser shows an answer that came from the server.
- If the app keeps anything, the made-up record is still there after a restart.
- At phone width, nothing is cut off.
