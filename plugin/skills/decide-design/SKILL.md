---
name: decide-design
description: >-
  Use when the user says "/decide-design", "give me design options", "help me
  pick a look", "design overhaul" or "let me choose fonts, icons and colours",
  or pastes a block starting "# ... design overhaul: my picks". Shows live
  samples and a phone preview of the picks together, then writes the picks to
  DESIGN.md and builds them. Do NOT use for trade-offs rather than looks (use
  decide), or for polishing one screen in a look that's already set.
metadata:
  author: Geoff
  version: 1.5.0
---

# Decide Design

Let the owner choose a new look by seeing it, then turn their picks into the design system and the code, one ordered, reviewed PR at a time.

A design choice made from a description is a guess. Every option on the sheet must be a real rendering of the product in that style, so the owner judges what they will get.

## Instructions

### Step 1: Ground in the project before drawing anything

1. Read `CLAUDE.md`, `DESIGN.md` (and the token file it mirrors, e.g. the `:root` block of the main stylesheet), the PRD or product spec, and any ADRs.
2. Write down the **non-negotiables** that every option must respect, and the **ratified records** an option would contradict. Typical ones: a content security policy that forbids remote fonts or images, an offline or PWA precache rule, a script/style size budget, WCAG contrast pairs checked by a test, minimum touch targets, a "light only" or "no animation" rule in the spec.
3. List what exists today for each element. The current look is always an option, labelled **Today**.

If `${CLAUDE_PLUGIN_ROOT}/scripts/design.py` exists (App Goblin ships it), it can do part of this. For a brand they already have, ask for the logo (SVG or PNG) or a saved page of their site. The first command says what it found and which questions to ask, and the second starts a kit: one small file with the brand's colors, letters and voice.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" brand <logo-or-page>...
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" kit --folder <project> --brand <#main-color>
```

### Step 2: Choose the questions and the options

An app with no look of its own yet doesn't need a blank page. With App Goblin's `design.py`, the first command below picks a starting point from their interview answers and names two others. Tell them all three in a line each, and let them choose. The second builds the sample book from it. Leave out `--kit` if there's none. Then put in the app's own words and screens, and go on to the check in Step 3.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" suggest --folder <project>
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" start <kind> --app "<name>" --page <page>.html --kit <project>/docs/goblin/kit.json
```

Otherwise:

1. Pick 6–10 elements that change how the product feels. These ten covered a full overhaul well: typeface, page headings, icons, pictures, home layout, buttons, cards and depth, a second colour, motion, dark or evening theme.
2. For each, offer **Today** plus 2–4 alternatives that differ in character, not in degree. Name each in two or three words and give it a one-line description.
3. Give each option a **build spec**: exact fonts and weights, colours as hex values, sizes, radii, durations. The copy-out block hands this to the build step, so it must be precise enough to implement without asking.
4. An option that contradicts a ratified record stays on the sheet if the owner might want it, but its description says what would have to change (e.g. "Needs a PRD UI-001 amendment first").

### Step 3: Build the sample book

Build one self-contained HTML page. [references/page-architecture.md](references/page-architecture.md) describes how it is made. [assets/example-sample-book.html](assets/example-sample-book.html) is a full working example (Fireside, a made-up journal app, ten questions) to adapt; don't write it from scratch.

- The page wears the project's **own current** design system, so only the samples carry the new looks.
- Every option card holds a live mini rendering of the product in that style, combined with the owner's other current picks.
- A sticky phone mockup on wide screens (inline on phones) shows the whole home screen built from every pick so far.
- Every colour and control size a sample uses comes from the page's `looks` data, never from the styles. That's what makes them checkable.
- Picks and notes save in `localStorage`. **Copy for Claude** copies a markdown block: one line per element with its pick and build spec, the notes, a "Keep while building" list of the non-negotiables from Step 1, and the closing line `End of my picks.` The same text is always visible in a read-only box, for when the clipboard is blocked.
- Preview fonts may load from Google Fonts on the sheet itself; the spec still says to self-host them if the product's CSP requires it.

**Check every sample before the owner sees the page.** Words need a contrast of 4.5 to 1 with what's behind them, shapes that mean something need 3 to 1, and a control is at least 44px high. If `${CLAUDE_PLUGIN_ROOT}/scripts/design.py` exists (App Goblin ships it), run:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" check <page>.html
```

It measures every mix of options and names each one that fails. Change that value and keep its character, or leave the option out, then run it again. Don't publish until it passes. Today's look is no exception: if it fails, show it fixed and tell the owner. Without the script, work out each pair in the `looks` data yourself.

If an artifact or page-publishing tool is available, read its page rules, then publish the HTML as a plain single page. Otherwise open it locally and give the path. Tell the owner to pick, press **Copy for Claude** and paste the result back. Then end the turn. The picks exist only in their browser until they paste them.

### Step 4: Write the picks into the design system

When the block comes back, keep it word for word. Every later step works from it, and a retyped hex value or a lost note builds the wrong look.

If `${CLAUDE_PLUGIN_ROOT}/scripts/design.py` exists (App Goblin ships it), save the pasted block to a file exactly as it came, with nothing before or after it, and run this first. It adds the block to `docs/goblin/DESIGN.md` unchanged. It refuses a block that was cut short, so ask for a new copy then:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" save --folder <project> --picks <file> --date <today>
```

Without it, check that the block ends with `End of my picks.` and paste it into the project's `DESIGN.md` yourself, unchanged, under a heading with today's date.

With App Goblin's script, the kit then carries the picks into the app. If there's no kit yet, start one from the color they picked for buttons. Set its colors, letters and sizes in `docs/goblin/kit.json` to the picks, and write it out as the app's tokens:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" tokens --folder <project> --css <the app's tokens.css>
```

Then:

1. Play it back as a short table of element and pick, and flag any pick that needs a ratified record changed.
2. Before building anything, check that the default branch's CI is green. If every PR fails the same way on code it did not touch (for example a new dependency advisory), fix that shared cause first in its own PR.
3. Check for open issues the picks supersede, and say on them which parts the picks replace.

### Step 5: File the build as one epic

One epic holds the picks, and its issues come in the order to build them. Each is one small PR, names its part of `DESIGN.md`, and can be built from its own text and the files it names.

1. **Foundation:** the token-level picks (fonts, colours, type, buttons, cards) become the project's design system. `DESIGN.md` marks the rest "built in #N", which keeps it honest and its token-sync test green.
2. **Components:** the icon set, then the illustrations.
3. **Layouts** that use them, such as the home screen.
4. **Motion**, after the parts it animates exist.
5. **Ratified-record changes**, such as a new theme the spec forbids: the amendment and the ADR go in the same PR as the code, and that PR waits for the owner's approval. They come last, so nothing else waits with them.

Leave out what stays as it is today, unless there's a note on it. What the owner wrote after "Also:" goes into the issue it's about.

**An issue points to a pick and doesn't copy it.** Name each colour by its token, like `var(--color-act)`, and never by its value. A value that's written out stays behind when the look changes.

**With App Goblin,** the look is one more epic of the app's plan. That's so when `${CLAUDE_PLUGIN_ROOT}/scripts/file_epic.py` and the project's `docs/goblin/epic.json` both exist. Use its `file-epic` skill from step 3 on, with these differences:

- **Add to the plan that's there.** Give the epic the next ID that nobody has used, like E5, with issues E5.1 and on. Never start a file of its own or use E1 again, because the ID is what stops a second filing. A later round of picks gets a new epic too. An older issue that's still open then shows the newer pick, and one that's closed stays as it was.
- **Name the picks in `builds`,** by the element's name in small letters with hyphens: `"builds": ["design:typeface", "design:home-layout"]`. The script stops at a part nobody picked, and at a pick without an issue.
- **Say what has to come first in `after`.** Every issue waits for the foundation by itself. A layout that needs the new icons waits for those only if you say so.
- **Leave the older epics as they are.** If one names a file that has moved since, correct that path. Issues that are closed on GitHub aren't touched.
- **Check for colours** once the pages are made, on each page of the new epic. `design.py` names every value that should be a token:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" raw --folder <project> --issue <project>/docs/goblin/epic/E5.1.md
```

- **Ask for one yes to the list.** The list shows the whole plan, so tell the owner that only the last epic is new.

**Without App Goblin,** file the epic with the picks table in it, and its issues under it in the same order. Write each in the six-part prompt format: role, goal, context, output format, acceptance criteria, constraints. Start the context with the pick, like "Pick 5, Home layout, in `DESIGN.md`".

### Step 6: Build one issue at a time

Every issue of a new look changes the same styles and tokens. Side by side they'd conflict, and each would be tested against a look that's about to change. So there's one lane, and only one PR open in it.

1. Free the shared resources first: a preview or dev server you left on the end-to-end test port makes the browser tests run against the wrong build.
2. Take the first open issue that waits for nothing. With App Goblin, its `start` skill finds it. Start from the newest default branch.
3. Build it, and check it against the words of its pick in `DESIGN.md` before you push. With App Goblin's `design.py`, also check that the branch writes no colour out:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" raw --folder <project> --base origin/main
```

   For the icons and the illustrations, App Goblin's `design.py` can draw a first set in the kit's colours: `draw` writes them and prints the HTML for each. Use what fits the picks, and make the rest yourself as original shapes. Never copy a known character, a logo or an artist's work. Then run `look` on every picture and on each page that shows one. It refuses a picture that's too heavy, one that a screen reader can't make sense of, and words that can't be read on it:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" draw --folder <project> --app "<name>" --to <the folder with the app's pictures>
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/design.py" look <picture-or-page>... --words <#colour> --words-in-dark <#colour>
```

   Leave the two colours out when no words sit on a picture.

4. Merge it when every required check is green and the latest review verdict for its HEAD is LGTM. Only the owner merges one that changes a ratified record.
5. Take the next one. If an issue is stuck or waits for the owner, go on with one that doesn't wait for it.

### Step 7: Report

Give each PR with its state, what changed in `DESIGN.md`, any value you had to adjust for contrast (with the reason), and what is still open.

If a choice is still hard to make by eye once real people use the app, App Goblin's `side-by-side` skill can let them settle it. It takes many visitors, so offer it only for an app that has them.

## Examples

### Example 1: Full overhaul (Fireside, December 2026)

The owner asked for "a font, more icons and images, centring, modern and beautiful". The sheet asked ten questions. They picked Instrument Serif and Sans, a wavy-underlined heading, hand-drawn icons, the "Letters" illustration, three square home tiles, pressed-paper buttons, tinted cards, plum, tender motion and an evening theme. The evening theme contradicted the PRD's "light only" rule, so the sheet flagged it and its issue carries the PRD amendment and waits for the owner. Before building, every PR was red on a new `cross-spawn` advisory; it was fixed first in its own PR. The foundation was merged before the next issue began.

### Example 2: A narrower question

The owner says "help me pick a button style and a card style". Build a two-question sheet with the same structure: still rendered samples, still a combined preview of one screen and still the copy block. It's one issue and one PR. With App Goblin that issue still gets an epic of its own, so it's filed and built like the rest.

### Example 3: The owner says "write my answers to DESIGN.md" but pasted nothing

The picks live in their browser. Ask them to press **Copy for Claude** and paste the block. Don't guess the picks or try to read their browser storage.

## Troubleshooting

### The page shows unstyled samples or the wrong font

Each sample root needs every `data-*` attribute set (the current picks merged with the option being shown). If one is missing, the CSS selectors for that element don't match. In the example, `render()` sets them all.

### An issue's end-to-end tests fail on CSP or header checks it didn't touch

Something else is serving on the test port (often a preview you started for the owner). Playwright reuses whatever is already listening there. Move your server to another port and rerun.

### A pick fails a contrast test

Choose the nearest value that passes, keep its character, and say so in the PR and in `DESIGN.md`. Never weaken the test.
