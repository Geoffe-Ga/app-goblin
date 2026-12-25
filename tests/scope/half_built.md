<!-- scope-slider-choices sheet=kiln-club-scope -->
# Resize the scope of: Kiln Club

The reviewer compared this work with the original ask and chose a size for each feature. This is the complete brief.

- Source: The idea and the interview, from docs/goblin/IDEA.md
- Work: The full spec in docs/goblin/SPEC.md, version {version}

## The original ask

````text
# The idea

> I cancel a class when the kiln breaks, and people should see which classes still have places.
````

## Estimated size

These are estimates, not targets to hit exactly.

| Measure | Asked | Now | Chosen | Change |
| --- | --- | --- | --- | --- |
| pieces of work | 7 | 7 | 12 | +5 (+71%) |

## Changes to make

### 1. EXPAND The class list: Skeletal (1 of 5) to Solid (3 of 5)

- Estimated impact: +3 pieces of work (2 to 5). App Goblin's pick is Solid. A full class that looks open brings a phone call. Each size is a guess.
- Origin: Requested in the ask. The ask says: "people should see which classes still have places"
- Against the ask: the ask lands at Lean (2 of 5). Over the ask.
- What exists now: Anyone sees each class and how many places it has.
- What must exist after: Everything in Lean, and: A canceled class is marked, and the reason is on it.
- Where: src/App.tsx:15, server/main.py

### 2. CUT Canceling a class: Solid (3 of 5) to Lean (2 of 5)

- Estimated impact: −1 pieces of work (3 to 2). App Goblin's pick is Lean. Today any member can cancel a class for everyone. Each size is a guess.
- Origin: Requested in the ask. The ask says: "I cancel a class when the kiln breaks"
- Against the ask: the ask lands at Lean (2 of 5). Matches the ask.
- What exists now: Everything in Lean, and: A canceled class can be opened again.
- What must exist after: The owner cancels a class.
- Where: server/main.py
- Reviewer note: Only me

### 3. EXPAND A waiting list: Skeletal (1 of 5) to Lean (2 of 5)

- Estimated impact: +3 pieces of work (0 to 3). App Goblin's pick is Lean. Popular classes fill up in a day. Each size is a guess.
- Origin: Not in the ask. Claude added it.
- Against the ask: the ask lands at Skeletal (1 of 5). Over the ask.
- What exists now: Not in the app.
- What must exist after: People put themselves on a list for a full class.

## Keep exactly as they are

- Payments: Lean (2 of 5). Members see what they paid, and the owner sees everyone's.

## Not touched by the reviewer

These stand at the size they started with. That is no choice yet, so ask about them before you build on it.

- Payments: Lean (2 of 5)

## The scale

1. Skeletal: Not present, or the barest version that runs.
2. Lean: The main path only, as simply as it can be done.
3. Solid: Adds the failures that real use will hit.
4. Thorough: Adds likely edge cases, with tests and docs.
5. Bloated: Every edge case anyone raised, written in.

## How to apply this

1. Restate each change in one line, then make the changes in the order listed.
2. For each CUT, delete the code, tests, docs, config and issues that exist only for what the target drops. Leave no flags, stubs, commented-out code or TODOs.
3. For each EXPAND, add only what "What must exist after" describes, plus the tests that change needs.
4. Do not add anything else. Touch the features under "Keep exactly as they are" only where these changes force it.
5. Stop and ask before removing a security or authorization check that no "Risk the reviewer accepted" line names, or if a change would break something the original ask requires.
6. Run the project's checks and fix what the changes broke. Do not lower a quality gate.
7. Do not commit, push or post anywhere until the reviewer says so.
8. Finish with a table of feature, estimated change and actual change, then the check results.
