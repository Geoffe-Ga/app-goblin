# Scope Sheet Schema

`scripts/build.py` validates every field below and lists every problem it finds. Unknown keys are rejected, so a typo cannot silently drop content. [example-sheet.json](example-sheet.json) is a complete sheet to copy from.

## Top level

| Field | Required | Notes |
|---|---|---|
| `id` | yes | Stable slug, e.g. `2026-12-24-due-date-reminders`. It keys the viewer's saved choices, so **keep it the same when you rebuild the same sheet**. |
| `title` | yes | What is being sized: a short noun phrase. |
| `stage` | yes | `planned` when nothing is built yet, `built` when the work exists. It sets the page's labels and the instructions in the copied brief. |
| `source` | yes | Where the ask came from: an issue, a doc, or "the prompt that opened this session". |
| `work` | yes | What will change: a branch and its base, or the plan's path. |
| `unit` | yes | The default measure (see [Choosing the unit](#choosing-the-unit)). |
| `ask` | yes | The original prompt or document, word for word. |
| `summary` | no | One or two sentences on how the work compares with the ask. |
| `unsure` | no | Where the estimates are weakest, as a list of strings. |
| `forecast` | no | What the page works out a time and a cost from (see [Forecast](#forecast)). |
| `first` | no | How many of the features to start with. The page puts them under their own heading, so a long sheet has a clear beginning. |
| `features` | yes | One entry per feature, with no upper limit. Put the biggest overshoot first, or what matters most when nothing is built yet. |
| `theme` | no | Brand tokens from DESIGN.md (see [Theme](#theme-from-designmd)). |

## Feature

| Field | Required | Notes |
|---|---|---|
| `id` | yes | Unique within the sheet: lowercase letters, digits, hyphens. |
| `name` | yes | A short name the user would recognize. |
| `origin` | yes | `asked`: the ask states it. `implied`: the ask cannot work without it but does not state it. `surfaced`: nobody asked for it. In a `planned` sheet the page says that Claude added it. |
| `quote` | when `asked` | The exact words in the ask that cover this feature. |
| `asked` | yes | The stop, 1 to 5, where the ask lands. Always 1 for `surfaced`. |
| `now` | yes | The stop, 1 to 5, where the work or the plan stands today. The slider starts here, unless the sheet is `planned` and there is a `pick`. |
| `pick` | no | The stop, 1 to 5, that you would build. The page marks it, and "Use all your picks" takes every one at once. In a `planned` sheet the slider starts here too. |
| `unit` | no | Overrides the sheet's `unit`. Totals are kept per unit and never added together. |
| `basis` | yes | One sentence on how the sizes were produced. Say which ones are measured. With a `pick`, say why in here too. |
| `refs` | no | `path:line`, issue or pull request references to start from. |
| `needs` | no | The other features this one can't do without (see [Need](#need)). |
| `levels` | yes | Exactly five, smallest first. |

## Need

A feature that is kept can depend on one that gets cut. The page then warns on both cards and offers each way out, and the brief lists what is still broken.

| Field | Required | Notes |
|---|---|---|
| `id` | yes | The other feature on this sheet. |
| `from` | yes | The stop, 1 to 5, from which this feature needs it. At 1 the page offers one way out only, because no stop goes without it. |
| `at` | yes | The smallest stop, 2 to 5, at which the other feature is enough. |
| `why` | yes | One sentence on what goes wrong without it. |

## Level

| Field | Required | Notes |
|---|---|---|
| `scope` | yes | What exists at this stop, concretely. Claude builds or cuts to this text, so name behavior rather than effort. |
| `size` | yes | The feature's total size at this stop, in its unit. Never smaller than the stop before it. |
| `risk` | no | What breaks or is exposed at this stop. |
| `uses` | no | What this stop is the first to need that costs money every month, by its `id` in `forecast.monthly`. |

## Forecast

With a forecast, the page says how long the chosen stops are likely to take and what they cost each month, and both move with the sliders. Leave out the part that you have no numbers for. Never fill in a guess of your own.

| Field | Required | Notes |
|---|---|---|
| `basis` | yes | What the numbers rest on, as a list of sentences. If there's too little to go on for a time, say that here. |
| `days` | no | A `low` and a `high`, both more than 0: the days that one of the sheet's `unit` took in work that was finished. It's a range, because no two pieces went at the same pace. |
| `monthly` | no | What costs money every month, as a list. |

Each thing in `monthly`:

| Field | Required | Notes |
|---|---|---|
| `id` | yes | What a stop's `uses` names. |
| `name` | yes | What the user would call it. |
| `low` | yes | The least it adds in a month, in US dollars. |
| `high` | yes | The most it adds. |
| `why` | yes | What that depends on, and where and when the price was read. |
| `always` | no | `true` for what every version needs, like hosting. |

Features that use the same thing pay for it once.

```json
"forecast": {
  "days": { "low": 0.4, "high": 0.7 },
  "monthly": [
    { "id": "hosting", "name": "Hosting", "low": 5, "high": 10, "always": true, "why": "$5 is the plan. Read at the host's price page on 2026-12-24." },
    { "id": "database", "name": "A database", "low": 0, "high": 5, "why": "It's nothing extra while it stays small. Read there too." }
  ],
  "basis": ["Five finished epics of 3 to 8 issues. Four of them fit this pace."]
}
```

In a `built` sheet, only what's added to the work takes time. A feature with a `unit` of its own is left out of the time.

## The five stops

| Stop | Name | Meaning |
|---|---|---|
| 1 | Skeletal | Not present, or the barest version that runs. |
| 2 | Lean | The main path only, as simply as it can be done. |
| 3 | Solid | Adds the failures that real use will hit. |
| 4 | Thorough | Adds likely edge cases, with tests and docs. |
| 5 | Bloated | Every edge case anyone raised, written in. |

## Choosing the unit

| What is being sized | Unit |
|---|---|
| A plan or spec, before any code | `issues`, counting the agent-sized issues each stop would take |
| Code | `lines`, counting code, tests and config together |
| A backlog | `issues filed` |
| A document | `doc lines` |
| A review or an audit | `findings` |

## Estimating the sizes

1. Measure `now` wherever it exists: `git diff --numstat <base>...HEAD -- <paths>`, `wc -l`, or a count from the tracker.
2. For a stop below `now`, count down: add up the functions, tests and sections that the stop keeps.
3. For a stop above `now`, compare with a similar piece of the same codebase.
4. Before anything is built, every size is an estimate, so say that in `basis`.

## Theme (from DESIGN.md)

The `theme` object takes the same shape as the `decide` skill's, so one block brands both sheets: `light` and `dark` palettes, `fonts` (`display`, `body`, `mono`), `fontsUrl`, `radius` and `source`. Every token is optional.

```json
"theme": {
  "source": "DESIGN.md",
  "light": { "bg": "#…", "surface": "#…", "sunken": "#…", "fg": "#…", "muted": "#…", "line": "#…",
             "accent": "#…", "accent-ink": "#…", "accent-soft": "#…", "rec": "#…", "rec-soft": "#…",
             "sev-low": "#…", "sev-med": "#…", "sev-high": "#…" },
  "dark":  { "…same tokens…": "#…" },
  "fonts": { "display": "\"Brand Serif\", Georgia, serif" },
  "fontsUrl": "https://fonts.googleapis.com/css2?family=…&display=swap",
  "radius": "8px"
}
```

Colors must be literal (`#hex`, `rgb()`, `hsl()`, `oklch()`, …). `sev-low` marks a feature that matches the ask, `sev-med` marks overshoot and risk, and `accent` marks the chosen stop. The page makes no network request unless `fontsUrl` is set.
