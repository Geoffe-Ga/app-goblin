# Can people who don't code finish the interview?

**Not proven yet. No real person has tried it.** This page says how three people will, and holds a note on each of them once they have.

Until then there's only a rehearsal. On December 24, 2026, Claude followed the interview seven times without seeing how it was built, and played eleven invented people. That found dozens of gaps, and [#486](https://github.com/Geoffe-Ga/app-goblin/issues/486) and [#559](https://github.com/Geoffe-Ga/app-goblin/issues/559) list the biggest. It can't show that a person would finish, because Claude answered its own questions.

## What has to be true

1. Three people finish the interview with no help, each with an idea of their own.
2. Every answer they gave can be traced to a decision or a line in the spec.

One who gives up is a result too. It gets a note, and the thing that stopped them gets an issue.

## Who to ask

- They don't write code, and they had no part in App Goblin.
- They have an idea they'd really like to exist. Made-up ideas get made-up answers.
- The three ideas are different kinds, like a shop, something for a club and something for one person.
- They use whatever they'd use anyway. One on a phone and one by voice would be best.
- They're adults.

## Before each one

Have App Goblin loaded in the Claude app they'll use, with a new chat. Then tell them this, in your own words:

> I'm trying out an app that asks people about an app they'd like to have. I'm testing the app and not you, so nothing you do is wrong. It takes about half an hour, and you can stop whenever you like.
>
> I'd like to write a short note about how it went, on a page that anyone can read. It says what kind of app you had in mind, whether you finished and what got in the way. It doesn't have your name or what makes your idea special. You can read it first, and you can say no now or later. Is that OK?

Without a clear yes, you can still try it with them. Then nothing about it goes on this page.

## While they do it

Give them one sentence to start with: "Tell it what you'd like to build." After that, only watch.

- **Don't help.** If they ask you something, say: "What would you do if I weren't here?"
- **Write down** when they started and stopped, each place where they paused, reread or asked, and the words they used for it.
- **If they're stuck for five minutes,** ask whether they want to stop. If you help them, that's fine for them, and it doesn't count as finished with no help.

At the end, ask three things. "What was the hardest part?" "Did it ask anything you couldn't answer?" "Is what it wrote down what you meant?"

## Afterwards

1. Let App Goblin take their answers through the decisions and the spec. They don't need to be there for it, if they've said that you may go on with their idea.
2. Check that no answer got lost. It has to name every one of them:

```bash
python3 plugin/scripts/spec.py trace --folder path/to/the/app
```

3. Write the note below, show it to them, and add it here only once they've said yes to those words.
4. File an issue for each thing that got in the way.
5. Keep their idea file private. It holds their words, and only the note goes here.

## The note

```markdown
### The date

- **Kind of app:** a shop, a club, something for one person
- **How:** typed on a phone, typed on a computer, or by voice
- **Finished with no help:** yes or no, and how long it took
- **What got in the way:** in their words, if they said those may be used
- **Every answer traced:** how many answers, and what `trace` printed
- **What changed because of it:** a link to each issue
- **They read this note and said yes to it:** the date
```

## The three notes

None yet.
