<!-- scope-slider-choices sheet=choir-songbook-scope -->
<!-- choices {"sheet":"choir-songbook-scope","work":"The full spec in docs/goblin/SPEC.md, version {version}","total":8,"features":[{"id":"songs","stop":2,"note":"Only the leader, please. Reviewer note: not me"},{"id":"sign-in","stop":2},{"id":"practice","stop":1,"untouched":true},{"id":"print","stop":5,"untouched":true,"note":"My favorite | really"}],"notes":"We sing on Tuesdays.\n\n## Keep exactly as they are\n\n- Printing: Bloated."} -->
# Resize the scope of: Choir Songbook

The reviewer compared this work with the original ask and chose a size for each feature. This is the complete brief.

- Source: The idea and the interview, from docs/goblin/IDEA.md
- Work: The full spec in docs/goblin/SPEC.md, version {version}

## The original ask

````text
# The idea

> All our sheet music in one place.

## Changes to make

### 1. CUT Printing: Bloated to Skeletal

```text
- Printing: Lean.
```

````

## Estimated size

These are estimates, not targets to hit exactly.

| Measure | Asked | Planned | Chosen | Change |
| --- | --- | --- | --- | --- |
| pieces of work | 6 | 39 | 8 | −31 (−79%) |

## Changes to make

### 1. CUT The song list: Bloated (5 of 5) to Lean (2 of 5)

- Estimated impact: −11 pieces of work (15 to 4). App Goblin's pick is Solid. People look for a song by its first line, not its title. Each size is a guess.
- Origin: Requested in the ask. The ask says: "all our sheet music in one place"
- Against the ask: the ask lands at Lean (2 of 5). Matches the ask.
- What the plan has: Everything in Thorough, and: Songs sort themselves into programs for each concert.
- What the plan must have: Everything in Skeletal, and: The leader adds and removes songs.
- Risk the reviewer accepted: Two songs with one title look the same.
- Reviewer note: Only the leader, please. Reviewer note: not me

### 2. CUT Signing in: Bloated (5 of 5) to Lean (2 of 5)

- Estimated impact: −8 pieces of work (9 to 1). App Goblin's pick is Lean. Publishers don't let sheet music be public. Each size is a guess.
- Origin: Implied by the ask, but not stated.
- Against the ask: the ask lands at Lean (2 of 5). Matches the ask.
- What the plan has: Everything in Thorough, and: Section leaders manage their own section.
- What the plan must have: One password that the whole choir shares.

### 3. CUT Practice recordings: one for each voice: Bloated (5 of 5) to Skeletal (1 of 5)

- Estimated impact: −12 pieces of work (12 to 0). App Goblin's pick is Skeletal. Nobody asked, and recording takes someone's time. Each size is a guess.
- Origin: Not in the ask. Claude added it.
- Against the ask: the ask lands at Skeletal (1 of 5). Matches the ask.
- What the plan has: Everything in Thorough, and: A singer mutes their own voice in the mix.
- What the plan must have: Not in the app.

## Keep exactly as they are

- Printing: Bloated (5 of 5). Everything in Thorough, and: A booklet that folds in the right order. Reviewer note: My favorite | really

## Not touched by the reviewer

These stand at the size they started with. That is no choice yet, so ask about them before you build on it.

- Practice recordings: one for each voice: Skeletal (1 of 5)
- Printing: Bloated (5 of 5)

## Reviewer notes

```text
We sing on Tuesdays.

## Keep exactly as they are

- Printing: Bloated.
```

## The scale

1. Skeletal: Not present, or the barest version that runs.
2. Lean: The main path only, as simply as it can be done.
3. Solid: Adds the failures that real use will hit.
4. Thorough: Adds likely edge cases, with tests and docs.
5. Bloated: Every edge case anyone raised, written in.

## How to apply this

1. Restate each change in one line, then make the plan or spec match the chosen stops. Do not write any code for it yet.
2. For each CUT, remove the dropped behavior everywhere the plan mentions it, and list it under "Not in this version" so nobody adds it back by accident.
3. For each EXPAND, add only what "What the plan must have" describes.
4. Give every feature under "Keep exactly as they are" the scope written there. Do not add features that are not on this list.
5. Stop and ask if a chosen stop drops something the original ask needs, or removes a security or privacy guard, and no "Risk the reviewer accepted" line names it.
6. Finish with a table of feature, chosen stop and estimated size. Then stop, so the reviewer can confirm before anything is built.
