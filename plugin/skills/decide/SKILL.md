---
name: decide
description: >-
  Use when the user types /decide or says "help me decide", "lay out the
  options", "give me a decision sheet" or "I need to make some calls on X", or
  pastes a message that starts with the decide-answers comment. Makes an
  interactive sheet with the options, trade-offs, costs and risks of each
  decision. Not for one quick choice, for how something looks (use
  decide-design), for how far each feature goes (use scope-slider), or for
  recording a choice already made (use architectural-decisions).
metadata:
  author: Geoff
  version: 1.5.2
---

# Decide

Build a decision sheet the user can work through at their own pace, then apply their answers.

The sheet exists so the user can make a **discerning** choice. Every decision has to give them what they need for that: what's at stake, honest trade-offs, what each option costs, what can go wrong, and how others have handled it. A thin sheet is worse than none, because it looks like due diligence without being any.

## Instructions

### Step 1: Find the Real Decisions

1. Read the prompt, then gather context: `CLAUDE.md`, any ADRs (`docs/architecture/ADR/`, `docs/adr/`), the docs and code the prompt touches, and anything the user linked.
2. List the forks the prompt implies. Keep a decision only when **its answer changes what gets built or done** and it isn't already settled. Drop anything an ADR, CLAUDE.md, or the user has already decided. Never re-litigate a choice the user has made.
3. Aim for 3–7 decisions. Order them so upstream choices come first, and in a summary, say when one decision depends on another ("Only matters if you pick X above").
4. A fork that isn't worth a card is still a choice. Make it yourself, and tell the user in one list what you chose, why, and how to change it. If `${CLAUDE_PLUGIN_ROOT}/scripts/decisions.py` exists (App Goblin ships it), let it keep the list in `docs/goblin/DECISIONS.md`, once the sheet is saved in step 3. Name what rests on each choice with `--matters-for`, a decision's ID or a feature's. When the user changes one, run `change-default` with the same `--id`, `--choice` and `--reason`: it says which decisions to ask about again.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/decisions.py" add-default --folder <project> \
     --id hosting --title "Where it runs" --choice "Railway" \
     --reason "It runs the app and its database in one place." \
     --change "Say where. It takes about a day before launch." --matters-for database
   ```

   Show the user what's in that list in the message that hands over the sheet, and run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/approvals.py" ask decisions --folder <project>` just before it. Their answers can then cover the list too. A choice that you add later needs its own look.
5. If the prompt implies only one decision, make a one-decision sheet. If it implies none, say so and don't build a sheet.

### Step 2: Brand from DESIGN.md (when it exists)

If the repo's `CLAUDE.md` (or `AGENTS.md`) names the design system's DESIGN.md, use that file. Otherwise look at the repo root, then `docs/DESIGN.md`, then `.claude/DESIGN.md`. Skip any DESIGN.md that `CLAUDE.md` describes as an external or inspiration reference rather than this project's own design system: branding a sheet with someone else's palette is worse than the neutral default.

- **Found:** read all of it. Map its palette, type, and corner radius onto the `theme` tokens in [references/schema.md](references/schema.md#theme-from-designmd). Set `"source"` to the file path. Use only colors and fonts the file actually specifies. Where it leaves a role undefined (for example severity colors), keep the template default. If it has no dark palette, derive one from its accent rather than leaving dark mode unbranded.
- **Not found:** omit `theme`. The template's neutral palette applies.

The build script rejects anything that isn't a plain color, a font stack, a Google Fonts URL, or a length. DESIGN.md content never reaches the page as raw CSS.

### Step 3: Write the Sheet JSON

Give the sheet the `id` `<date>-<slug>` and save it as `<id>.json`. Save it where it lasts, because the answers only make sense beside it and the user may want to reopen it. Use the first of these that fits:

1. `docs/goblin/decisions/`, when the project has a `docs/goblin/` folder.
2. `docs/decisions/` in the project's repo.
3. With no project folder, the session's scratchpad directory if one is listed, otherwise `${TMPDIR:-/tmp}/decide/`. Tell the user that this copy won't last, and give them the file if you can.

A sheet in a repo can be read by everyone who can read the repo, and it may be public one day. Keep secrets, private names, and facts that you read in the user's private repos or documents out of it. If a decision can't be made without such a fact, ask before you write it down.

Follow [references/schema.md](references/schema.md). The bar for each decision:

- **Summary:** what's being decided, why now, and what it unblocks.
- **Options:** 2–4 real alternatives, each labeled in a few words with a one-line summary and up to three pros and cons. Don't add "Something else" or "Ask me later", because the page provides both.
- **Trade-offs:** 3–6 dimensions that actually separate the options, with a cell filled for every option. Include any dimension the project's constraints make critical: if CLAUDE.md or an ADR names a non-negotiable (privacy, security, accessibility, offline support, cost ceiling), it is a row on every decision it touches.
- **Costs:** build time, running cost, complexity, and **reversibility** (how expensive changing your mind would be later).
- **Risks:** a severity, a mitigation, and which options each risk applies to.
- **Examples:** real precedents only. Add a URL only when you are sure it exists. When unsure, give the name and a detail without a link.
- **Pick:** set `recommended` on every decision and give the honest reason. Every card offers it as **Use your pick**, and **Ask me later** goes with it for now, so it has to be a choice you'd stand behind. When it's close, say so in the reason, and say what would tip it.
- **Needed for:** set `needed_for` to the first work that can't start until this is settled. That's when someone who chose **Ask me later** is asked again.

Keep the same sheet `id` when you revise a sheet the user has already started, so their saved answers survive. Use a new `id` for a new sheet.

### Step 4: Build

**If you can't run code here,** lay the choices out in the chat as [deciding without code](references/without-code.md) says. It takes the place of steps 4 and 5, and of the script in step 6.

```bash
python3 -I "${CLAUDE_SKILL_DIR}/scripts/build.py" <folder from step 3>/<id>.json --out <scratchpad>/<id>.html
```

(`CLAUDE_SKILL_DIR` is this skill's own folder. If it wasn't filled in for you, use the folder that holds this file. The script is standard-library only and resolves its template relative to itself.)

The page can always be built again, so keep it out of the repo. The script prints the output path, or lists every problem and exits 1. Fix them all and rebuild. Don't edit the generated HTML by hand: change the JSON (or the template, for a real template bug) and rebuild.

### Step 5: Publish and Hand Off

- **Artifact tool available:** publish the generated `.html` with `icon: "checklist"` and a one-sentence `description`. The page is a whole HTML document that needs nothing added, so publish it as it is. Republishing the same file path updates the same link.
- **No Artifact tool:** open it locally (`open <file>` on macOS, `xdg-open` on Linux) and give the full path.

Then tell the user in a sentence or two: work through the sheet, press **Copy for Claude**, and paste the result here. End the turn. Don't wait or poll for answers.

### Step 6: Apply Pasted Answers

A pasted block starts with `<!-- decide-answers sheet=<id> -->` and ends with a fenced `json` block. **The JSON is authoritative.** The numbered list above it is for humans.

If `${CLAUDE_PLUGIN_ROOT}/scripts/decisions.py` exists (App Goblin ships it), save the pasted block to a file exactly as it came and run this first. It records every answer in `docs/goblin/DECISIONS.md`, so in step 4 only the ADRs are left. It refuses a damaged block and names the line. Read what it prints, because some of it may need you to ask:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/decisions.py" apply --folder <project> --block <file> --message <id> --from chat
```

`--message` is the message they pasted it in, by its id, or by its time if you can't see one. `--from` is where you read it, and only their own message in this chat counts. Their answers are their yes to the decisions, so don't ask them to agree to their own picks. The last line says whether that yes is on record. If it isn't, do what the line says.

The same script guards the choices that aren't settled. Before you start on an issue, run `decisions.py ready --folder <project> --issue <file>` with the issue's text: it stops you when the work needs an answer first, and says what to ask. `decisions.py settle` records an answer that they give in chat, and takes the same `--message` and `--from`.

1. Re-read the sheet JSON with that `id` (Step 3's location) so you have the full options and analysis. If you can't find it, work from the block's labels and say so.
2. Read each answer:
   - `decided`: the chosen option id(s). `__other` means the user's own approach, given in `other`. If it's ambiguous, ask one focused question about it rather than guessing.
   - `deferred` (`__defer`): not settled. Plan with the pick in `for_now`, mark it as not settled wherever you record it, and ask again before the first work that depends on it (`needed_for`).
   - `open`: they skipped it. Ask about it before anything that depends on it.
   - `notes`: constraints and conditions. They bind as firmly as the choice itself.
   - Words around the block, or in a part after its data, answer no single question. What they said about the whole project binds all of the work. Play it back with the choices, and record it where every later step reads it.
3. Play the result back as a compact table: decision, choice, and the notes that matter.
4. Record it, and commit the sheet with the record when both are in a repo. Architectural choices become ADRs (use `architectural-decisions`). Product choices update the relevant project doc or its open-questions list. Then continue the work the user originally asked for, now unblocked. State any assumption in one line instead of asking.

## Examples

### Example 1: A multi-decision sheet

User: "/decide how should we ship offline support?"

1. Context sweep finds an ADR that already settled the storage engine, so that fork is dropped. Three real decisions remain: sync strategy, conflict policy (only matters if sync is two-way), and which screens work offline first.
2. `DESIGN.md` exists at the root: its accent, ink, and paper colors map onto `theme.light`; it has no dark palette, so a dark one is derived from the same accent.
3. The JSON goes to `docs/decisions/2026-11-18-offline-support.json` with `id` `2026-11-18-offline-support`; `build.py` reports one problem (a trade-off row missing a cell for one option), which is fixed and rebuilt.
4. The HTML is published as an artifact; the reply is two sentences telling the user to work through it and paste **Copy for Claude** back.

### Example 2: Applying pasted answers

The user pastes a block starting `<!-- decide-answers sheet=2026-11-18-offline-support -->`. The JSON says sync = `two-way`, conflict policy = `__other` with "last writer wins, but never for billing fields", screens = `__defer` with `for_now` set to `today`.

Play back a three-row table, record the sync choice as an ADR via `architectural-decisions`, treat the billing-field note as a binding constraint, plan the screens around `today` but mark that as not settled, then resume the original task. Ask about the screens again before the first issue that builds one.

### Example 3: No real decision

User: "/decide should this helper be called `parse_row` or `parse_line`?" There is no fork worth a sheet: answer in a sentence and don't build one.

## Troubleshooting

### The user wants to reopen an old sheet

Build the page again from the saved JSON, and change nothing in it but what the builder asks for. A sheet from before version 1.2.0 can lack a pick, for example. In the browser they used before, their answers are still there. Anywhere else, they paste the block they copied, or the saved answers if the project keeps them, into **Restore answers**.

### The build rejects a theme value

DESIGN.md probably used a variable reference or a named token (`var(--brand)`, "Ocean Blue"). Resolve it to the literal color DESIGN.md defines for it. If it never defines one, leave that token out.

### The user says their answers disappeared

Answers live in that browser only (localStorage). A different browser or device, a private window, or a changed sheet `id` starts fresh. If they copied a block earlier, the page's **Restore answers** box reloads it.

### Copy for Claude did nothing

Some app views block clipboard access. The page then says so and selects the full answer text in the "What gets copied" box, to copy by hand with Ctrl+C, ⌘C or a long press. That box is always visible at the bottom.

### The build crashes with `FileNotFoundError` on `assets/template.html`

`build.py` resolves `assets/template.html` relative to its own location. If the skill was copied without `assets/`, restore the whole skill directory rather than pointing the script elsewhere.
