# Sizing without code

For a chat where you can't run code, so there are no sliders to move. Steps 1 to 4 hold as they are: the ask word for word, every feature, five sizes for each, and a guess at the work in each size.

## 1. Let them choose in the chat

List the features with a number each, the ones that matter most first. Many people read this on a phone, so send five at most in one message, and wait for the answers before the next five.

```markdown
**1. Signing in.** You asked for it. My pick is Lean, because the page shows phone numbers.

- **Skeletal, 0:** nobody signs in, so anyone with the address sees every phone number.
- **Lean, 1:** one code for the whole street.
- **Solid, 4:** each neighbor signs in with a link by email.
- **Thorough, 6:** you see who's in, and take people out.
- **Bloated, 9:** each street gets its own list.
```

- Say whether they asked for it, whether the ask can't work without it, or whether you added it.
- Say what each size adds, as something they could see, and about how much work it is in all. Say once what the number counts, and that it's a guess.
- Put the risk on the size that brings it. That's any size that drops something they asked for, or a guard for privacy, security or data.
- Say your pick and why. For work that exists, say which size it has today.

End with how to answer: "Reply like *1 Lean, 2 Skeletal, the rest your picks*."

## 2. Check what they chose

- **A cut that breaks something they keep:** say so, and ask which way out they want.
- **A size they didn't mention** stands where it started, at your pick or at what's there today. Nobody chose it, so name it when you ask for the yes. "The rest your picks" is a choice.
- **A note** can ask for more or less than a size holds. Settle it before you go on.

## 3. Write it down

- **For an App Goblin spec** (the project has a `spec.json`), write `SCOPE.md` the way the `write-spec` skill says.
- **Anywhere else,** list each feature with its size and what that holds, then everything that was cut under "Not in this version". Go on as step 7 says for `planned` or `built`.

Give them the file to keep, and wait for their yes before anything gets built, cut or changed.
