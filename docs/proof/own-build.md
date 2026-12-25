# What building App Goblin taught us

App Goblin was built the way it tells other people to build: a written plan, small issues, one pull request each, and a review before each merge once the reviewer was connected. So its own build is its first test. This page says what went wrong and what changed because of it.

Everything here was read on GitHub on December 24, 2026. Dates are Pacific time, and the newest entry is last.

## December 24, 2026: the first day

### 1. The repo's very first checks failed

- **What happened:** the first commit [failed its checks](https://github.com/Geoffe-Ga/app-goblin/actions/runs/51699018330) on Python 3.11 and passed on 3.13.
- **Why:** Python 3.11 brings an old setuptools with known security holes, and the audit was right to stop it.
- **What fixed it:** [#1](https://github.com/Geoffe-Ga/app-goblin/issues/1) asks for a newer setuptools. [#70](https://github.com/Geoffe-Ga/app-goblin/issues/70) does the same in sgsg, the tool that set the repo up, so the next app starts clean.

### 2. The setup tool's checks didn't check the app

- **What happened:** the checks that sgsg wrote needed [repairs by hand](https://github.com/Geoffe-Ga/app-goblin/commit/d27f184e8dcd0ad6abc6b05b84b0b84b82890e15) before they looked at the app's own code.
- **Why:** they pointed at a folder the app doesn't have, and CI ran different steps from the script a person runs.
- **What fixed it:** [#69](https://github.com/Geoffe-Ga/app-goblin/issues/69) and [#70](https://github.com/Geoffe-Ga/app-goblin/issues/70) repair sgsg itself. CI now runs the same script as a person, plus the hooks in entry 6. [#71](https://github.com/Geoffe-Ga/app-goblin/issues/71) and [#72](https://github.com/Geoffe-Ga/app-goblin/issues/72) hold the rest and are still open.

### 3. A setup command turned the main branch red

- **What happened:** Claude's own setup command opened [#294](https://github.com/Geoffe-Ga/app-goblin/issues/294) with two more workflows. It was merged seconds after its checks started, and they failed. Other open pull requests then failed the same way, [#295](https://github.com/Geoffe-Ga/app-goblin/issues/295) among them.
- **Why:** the new workflows used outside actions that weren't pinned to a commit. One was a second review that took its rules from the pull request it was judging.
- **What fixed it:** [#296](https://github.com/Geoffe-Ga/app-goblin/issues/296) removed both files. The connect-reviewer skill ([#325](https://github.com/Geoffe-Ga/app-goblin/issues/325)) now tells people to steer clear of that command, and to close its pull request if they already ran it.

### 4. A test passed for the wrong reason

- **What happened:** [#295](https://github.com/Geoffe-Ga/app-goblin/issues/295) promised that a damaged file could never flood a new chat with text, and had a test for it. The reviewer found that a very long version number still got through.
- **Why:** the test's damaged version had the wrong shape, so an earlier check caught it. The test would have passed with no protection at all.
- **What fixed it:** [#295](https://github.com/Geoffe-Ga/app-goblin/issues/295) itself, before it merged. The new tests were seen failing on the old code first.

### 5. Two good changes broke each other

- **What happened:** [#331](https://github.com/Geoffe-Ga/app-goblin/issues/331) [failed its checks](https://github.com/Geoffe-Ga/app-goblin/actions/runs/51705473944) although its own code was sound.
- **Why:** it moved a small function. While it was being written, two other pull requests merged that used the function in its old place.
- **What fixed it:** [#331](https://github.com/Geoffe-Ga/app-goblin/issues/331) put the function back where the others look for it. Bring in the main branch right before a push, above all when several people or threads build at once.

### 6. The hooks ran only in CI

- **What happened:** four runs failed on the pre-commit hooks alone, in [#301](https://github.com/Geoffe-Ga/app-goblin/issues/301) ([once](https://github.com/Geoffe-Ga/app-goblin/actions/runs/51703285870), and [again](https://github.com/Geoffe-Ga/app-goblin/actions/runs/51703574315)), [#312](https://github.com/Geoffe-Ga/app-goblin/actions/runs/51704136773) and [#368](https://github.com/Geoffe-Ga/app-goblin/actions/runs/51709446323).
- **Why:** `check-all.sh` doesn't run the hooks, so a person who ran every check still met new ones in CI.
- **What fixed it:** each pull request fixed its own code. The cause is still there, in [#379](https://github.com/Geoffe-Ga/app-goblin/issues/379). Until it's fixed, run `pre-commit run --all-files` before a push too.

### 7. Copied skills pointed at a folder that isn't there

- **What happened:** decide and scope-slider told Claude to run a script inside the person's own repo.
- **Why:** they were written for a repo that holds its own skills. An installed plugin keeps them somewhere else.
- **What fixed it:** [#339](https://github.com/Geoffe-Ga/app-goblin/issues/339). The skills now name their own folder, and the build fails if any skill points into a repo's folder again.

### 8. The server believed what callers said about themselves

- **What happened:** the limit on calls told callers apart by an address in a header. A caller could have sent a new address each time.
- **Why:** that header can be trusted only behind a host that writes it itself, and the server didn't ask whether it was behind one. The review of [#309](https://github.com/Geoffe-Ga/app-goblin/issues/309) noticed.
- **What fixed it:** [#332](https://github.com/Geoffe-Ga/app-goblin/issues/332). The header counts only when a setting says so, and the safe answer is the default.

### 9. The reviewer asked for a key it already had

- **What happened:** after saving the review token, a person could be told to save it again.
- **Why:** a review of a closed pull request leaves no answer, so the script went on reading the old one. In Duet the script couldn't start a review again either, because GitHub refuses that there.
- **What fixed it:** [#333](https://github.com/Geoffe-Ga/app-goblin/issues/333). An old answer no longer counts, and the script names two ways round the refusal.

### 10. The plan named a settings file on its way out

- **What happened:** the server's issue, [#52](https://github.com/Geoffe-Ga/app-goblin/issues/52), was going to use a `railway.toml` file.
- **Why:** nobody had checked that the file still has a future. [Railway's docs](https://docs.railway.com/infrastructure-as-code) say that new services can't use the file, and that it stops being read on January 1, 2027.
- **What fixed it:** [#315](https://github.com/Geoffe-Ga/app-goblin/issues/315) ships the server without it, and [server.md](../server.md) lists the settings instead. Read the host's own page before building on a plan.

### 11. A big half-built app could look like a new idea

- **What happened:** in a very large repo, the start skill could miss all the code and offer to start from nothing.
- **Why:** GitHub cuts long file lists short, and the cut could come before any code.
- **What fixed it:** [#349](https://github.com/Geoffe-Ga/app-goblin/issues/349) asks for the top folder first. An app can still be missed if a huge repo has no code at the top.

### 12. GitHub's usual commands are refused in Duet

- **What happened:** many skills file issues and open pull requests with GitHub's own command line tool. In Duet, `gh pr` and `gh issue` are refused.
- **Why:** the skills were written on a computer, where those commands work.
- **What fixed it:** the plugin has its own GitHub helper, which began with [#301](https://github.com/Geoffe-Ga/app-goblin/issues/301). Moving the skills over to it is [#6](https://github.com/Geoffe-Ga/app-goblin/issues/6), still open.

## What keeps coming back

- **See a test fail before you trust it.** Entry 4 is the clearest case.
- **Checks should be the same everywhere.** Entries 2 and 6 are both a gap between what a person runs and what CI runs.
- **Look at the real thing, not at what it was last time.** That covers the main branch (5), a host's docs (10) and a tool in a new place (7 and 12).

## Add an entry

Add one when something went wrong that a careful person could meet again. Give the date, what happened, why, and the issue or pull request that fixed it. If it isn't fixed, say so and link the open issue. This page is public, so leave out names, keys and any security hole that isn't fixed yet.
