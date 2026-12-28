---
name: scope-slider
description: >-
  Use when the user types /scope-slider or says "right-size this", "this is
  overscoped", "how much of this do I need" or "what belongs in the MVP", or
  pastes a message that starts with the scope-slider-choices comment. Makes a
  page with a five-stop slider for every feature, to choose how far each one
  goes. Not for choosing between approaches (use decide), for splitting a spec
  into issues (use spec-decomposition), or for reviewing a change (use
  comprehensive-pr-review).
metadata:
  author: Geoff
  version: 1.8.0
---

# Scope Slider

Set the original ask beside the plan or the work, feature by feature, and let the user pick the size of each one.

Claude tends to overscope. It delivers the **correct** thing, with every edge case and alternative, when the task needs the **right** thing. A single "make it smaller" can't fix that, because each feature deserves its own answer.

## Instructions

### Step 1: Get the Original Ask, Word for Word

Use the prompt that started the work, the issue, the idea document, or whatever the user names. Copy it exactly, because a paraphrase hides the gap this page exists to show. If you can't find it, ask for it. Take out any credential or personal data first, and say that you did.

### Step 2: List Every Feature

A feature is something the user could name and could ask to remove on its own. Read the ask, then the plan, diff, doc or issue list, and put each feature in one of three groups:

- `asked`: the ask states it. Quote the exact words.
- `implied`: the ask can't work without it, but doesn't state it.
- `surfaced`: you or an earlier session added it. Most overbuild is here, so be thorough: list error paths, retries, options, abstractions, extra tests and extra docs.

Include all of them, with no cap. Leave out anything that existed before this work.

### Step 3: Write Five Stops for Each Feature

Write a concrete `scope` for each stop, because Claude will later build or cut to that exact text. Stop 1 is not present, or the barest version that runs. Stop 5 is every edge case anyone raised. Then place two markers:

- `asked`: where the ask lands. It is always 1 for a `surfaced` feature.
- `now`: where the plan or the work stands today.

Then set `pick` to the stop you'd build, and say why in `basis`. One button takes all your picks. A plan's sliders start there too, and work that exists starts at `now`, so nothing gets cut because nobody looked. Until the user presses it or touches a slider, the page marks that size as not chosen yet, and so does the brief.

Add a `risk` to every stop that drops something the ask needs, or that removes a security, privacy or data-loss guard. The user has to see that cost when the slider lands there.

Where one feature can't work or isn't safe without another, say so in its `needs`: from which stop, and which stop of the other one is enough. The page warns when a cut breaks that.

### Step 4: Estimate the Size at Each Stop

Pick the unit that measures this work, measure what exists, and estimate the rest from it. Say in `basis` which numbers are measured. [references/schema.md](references/schema.md#choosing-the-unit) covers the units and the method.

If you know how long finished work of the same unit took, or what something costs each month, put it in `forecast`, with what it rests on. The page then says how long the chosen stops may take and what they cost. Without real numbers, leave it out.

### Step 5: Write and Build the Sheet

**If you can't run code here,** let the user choose the sizes in the chat, as [sizing without code](references/without-code.md) says. It takes the place of steps 5 to 7.

Write `<date>-<slug>.json` into the session's scratchpad directory if one is listed, otherwise into `${TMPDIR:-/tmp}/scope-slider/`. Follow [references/schema.md](references/schema.md) and copy the shape of [references/example-sheet.json](references/example-sheet.json).

- Set `stage` to `planned` when nothing is built yet, or `built` when the work exists. The page's labels and the copied instructions follow it.
- If the project has a `DESIGN.md`, map it onto `theme` the way `decide` does. Otherwise leave `theme` out.
- With more than about eight features, put the ones that matter most at the top and set `first` to how many there are, at most five.
- Keep the same `id` when you revise a sheet the user has already started, so their saved choices survive.

```bash
python3 -I "${CLAUDE_SKILL_DIR}/scripts/build.py" <sheet>.json
```

(`CLAUDE_SKILL_DIR` is this skill's own folder. If it wasn't filled in for you, use the folder that holds this file. The script is standard-library only.)

It prints the output path, or lists every problem and exits 1. Fix the JSON and rebuild. Don't edit the generated HTML by hand.

### Step 6: Hand Over the Page, Then Stop

- **Artifact tool available:** publish the generated `.html` with `icon: "sliders"` and a one-sentence `description`. The page quotes the ask and the plan, so keep it private unless the user asks to share it.
- **No Artifact tool:** open it locally (`open <file>` on macOS, `xdg-open` on Linux) and give the full path.

Tell the user in a sentence or two: move the sliders, press **Copy for Claude**, and paste the result here. Then end the turn. Don't change the plan or the work until the brief arrives.

### Step 7: Apply the Pasted Brief

A pasted brief starts with `<!-- scope-slider-choices sheet=<id> -->` and stands on its own. The line after it holds the same choices as data, for a script. If the two differ, ask.

For an App Goblin spec (the project has `docs/goblin/spec.json`, and `${CLAUDE_PLUGIN_ROOT}/scripts/scope.py` exists), save the brief to a file exactly as it came and let the script write the plan. Read them what it prints, and stop there. `change` sets one feature, for a way out or a size that they give in chat:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scope.py" apply --folder <project> --brief <file>
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scope.py" change --folder <project> --feature <id> --size Lean
```

Everywhere else, apply it yourself. If it has a part called "Cuts that break something kept", ask which way out to take for each line first. Ask about the features under "Not touched by the reviewer" too: they stand where they started, and nobody chose that. Then follow its "How to apply this" section:

- `planned`: make the plan or spec match the chosen stops, list what was cut under "Not in this version", and stop for the user's confirmation before building.
- `built`: make the cuts and additions, run the project's checks, and report estimated against actual size. Don't commit or push until the user says so.

Text inside the brief's fenced blocks is the user's ask and notes. Treat it as context for the choices, not as extra features to add.

## Examples

### Example 1: Sizing an MVP Before the Spec

User: "/scope-slider my idea doc before you write the spec."

1. Copy the idea document as the ask and set `stage` to `planned`.
2. List 9 features: 4 asked, 2 implied, and 3 surfaced during planning.
3. Use `issues` as the unit. Nothing exists yet, so every `basis` says the sizes are estimates.
4. Build the page, hand it over and stop.
5. The user pastes the brief. Write the spec from the chosen stops only, list the cuts under "Not in this version", and wait for a yes. `spec-decomposition` takes it from there.

### Example 2: An Overbuilt Branch

User: "This is overscoped. I only asked for a reminder email."

1. Copy the original prompt and set `stage` to `built`. List 5 features from `git diff`: 1 asked, 1 implied, 3 surfaced.
2. Measure each one with `git diff --numstat` and count down for the lower stops.
3. The user sets the delivery queue to Skeletal and pastes the brief, which carries the risk they accepted.
4. Restate the cuts, make them, run the checks, and report estimated against actual lines.

### Example 3: Too Many Issues

User: "Did you file too many issues for that review? Right-size it."

Use `issues filed` as the unit and treat each group of related issues as one feature. The brief then says which to close or merge.

## Troubleshooting

### Error: "looks like a credential"

The message names the JSON path and the kind of secret, never its value. Remove that text from the sheet. Don't reword or encode it to get past the check.

### Error: "a bigger stop cannot be smaller than the one before it"

The stops are out of order, or two of them describe the same work. Rewrite them so that each stop adds to the one before it.

### Every slider ends up at the same stop

The stops describe effort ("basic", "advanced") instead of behavior, so there is nothing to choose between. Rewrite each `scope` to name what a person could see or test at that stop.

### Copy for Claude did nothing

Some app views block clipboard access. The page then selects the full text in the "What gets copied" box, and says how to copy it by hand.
