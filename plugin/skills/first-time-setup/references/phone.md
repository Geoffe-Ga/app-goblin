# With only a phone

Everything up to the first merged pull request works in a phone's browser. The review token is the exception: it comes from a command, and no way to run that command from a phone has been tested yet. Say so plainly, and don't invent one.

## What to tell them

Nothing stops. You go on building, one pull request at a time. For each one you give them a summary once its checks have passed, as [the page on the first pull request](first-pull-request.md) shows, and they press **Merge**. That works on the phone. What's missing is a second reader, so tell them in each summary that nobody but them has looked at it.

When they get to a computer of their own, or one that belongs to somebody they trust, use [the page on the token](token.md). It's done in one sitting, and nothing built until then has to be done again.

## What not to suggest

- **Running the command yourself, here in the chat.** The token would be printed where the chat keeps it.
- **An app or a GitHub Action from somebody else that signs in for them.** It would hold the key to their Claude plan.
- **A computer in a library or a shop.** Whoever runs it can see what's typed on it.
- **Sending the token to a friend who has a computer.** It works like a password.

If they ask whether there's another way, one is waiting to be tried: a computer that GitHub lends out in the browser. Nobody has shown yet that it works from a phone, so don't send them there as if it did.
