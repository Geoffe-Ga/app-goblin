# The spec and the scope without code

For a chat where you can't run code. The features, the sizes and the attack are the same. Two files replace what the scripts make, and a session that can run code turns them into the pages later. Tell the person that nobody has checked these two yet.

## The spec

Write `spec.json` in the form of [the example](spec-data.md), and give it to them as a file to keep. Go through it yourself, because no script does:

- Every answer in `IDEA.md` and every decision in `DECISIONS.md` is in some feature's `carries_out`.
- Every feature has five sizes, and only the first can have an empty `adds`.
- The `issues` are totals, so they never get smaller from one size to the next.
- Each side of [the attack](attack.md) has its list in `gaps`, empty or not.

Don't write a `SPEC.md`. It's made from this file, and a page that somebody typed gets refused.

## The scope

Let them choose the sizes in the chat, the way the `scope-slider` skill says for a chat without code. Then write `SCOPE.md` in this form and give it to them:

```markdown
# Salon Calls: the scope

1. **Booking a visit** (`booking`): Lean
   - Notes: No text messages, they cost money.
   - Settled: Nothing in this size sends one.
2. **Signing in for staff** (`staff-sign-in`): Lean (nobody chose it)

## What's in this version

- **Booking a visit:** a form that asks the salon for a day and a time, and a customer picks from the times that are free.
- **Signing in for staff:** one shared sign-in for the salon. Everyone who ever worked there still knows it.

## Not in this version

- **Booking a visit:** moving or canceling a visit, hours for each stylist, a waiting list.
- **Signing in for staff:** a sign-in for each person.
```

- The list has every feature in `spec.json`, with its exact name and `id`, and one of the five sizes. A script reads this part.
- `(nobody chose it)` goes after a size they never mentioned. "The rest your picks" is a choice, so leave it out there.
- `Notes` holds what they said beside a size, in their words. `Settled` says what you did about it.
- The two parts below are for them. Say what each size holds and leaves open, and name everything that was cut.

Show them the whole page and ask for their yes. Then tell them that the plan is ready, and that the next steps need Duet or Claude Code: they bring `IDEA.md`, `DECISIONS.md`, each decision sheet's file, `spec.json` and `SCOPE.md`, and nobody asks them to choose again.
