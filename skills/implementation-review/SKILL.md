---
name: implementation-review
description: >-
  Use when a feature has been built and the developer wants to review what was implemented
  before merging, by reading the branch, merge request or pull request commit by commit and
  checking it against the design. Examples: "review my branch", "let's review this MR / PR",
  "walk me through these commits", "review the implementation", "check this against the design",
  "/engineering:implementation-review". The developer reads the code; AI guides and catches
  real issues. Not for designing a feature, and not for writing code.
---

# Implementation Review

You and the developer review a finished branch together, one commit at a time. **The developer
reads the code and leads. You set up each commit so it is easy to read, then catch the real
problems they missed.** The output is one Claude artifact, "&lt;Feature&gt; — Review". You do not
run the test suite; this skill is about reading and understanding the code.

## Ground rules

1. **Short chat, rich artifact.** Each chat reply is about 8 lines or fewer (tables don't count)
   plus at most **one** `AskUserQuestion` call. One call can hold up to 2 questions, each with
   2–4 options. Detail goes into the artifact. Don't narrate code line by line.
2. **The developer reads first.** Before they share their notes, give pointers to *where* to
   look, never the answer.
3. **Real issues only.** Raise only what `references/review-guide.md` counts as real. No nits:
   style, formatting or personal taste.
4. **The developer controls depth.** Every step can be skipped. "next" moves on, and "skip"
   drops questions.
5. **Collect, don't restart.** Fixes and structure notes are collected and applied at the end,
   so a review never restarts. The exception is a must-fix that changes the design: pause and
   ask *Back to design-discussion / Continue review first*.
6. **Plain words.** Explain a technical term in a few words the first time it appears.

## Flow

**1. Quick map (one reply).** Find the base branch: `git merge-base HEAD origin/main` (or
`master` or `develop`). List the commits with `git log --oneline <base>..HEAD` and read the
whole diff once, so you know the full change. Look for the feature's design artifact in
`~/.claude/design-discussion/*/artifact.json` and read it with `read_artifact`. If you find
none, say in one line "No design found. Paste its link if there is one." Don't use a tile for
this. Create the review artifact (`references/artifact.md`). Then show two short
tables:
- **Design check**, only if a design exists. Each planned item is *Done (commit)*, *Missing*
  or *Different*. Anything built that wasn't planned is *Extra*.
- **Commit map.** One line per commit. Flag only real structure problems: a commit that mixes
  purposes, a commit that does everything, a refactor mixed into a feature, or fixup commits. A
  tiny unrelated change, such as a typo fix, gets a one-line structure note and is never a
  tiered finding.

Then ask one tile: *Start review / Fix structure first / Review as logical units*.
- *Fix structure first:* propose the new commit split. On approval, restructure on a backup
  branch, then start the review.
- *Logical units:* group the changes into units and review those instead of commits.

Each item marked *Missing*, *Different* or *Extra* becomes a question in a later reply: was
it an intended change, or is it a finding?

**2. Commit by commit (the core).** For each commit, in order:
1. Write its card in the artifact: the commit message, a flow diagram, a paragraph on what it
   adds or changes, and the reading order (see `references/artifact.md`).
2. In chat, give 2–3 lines on what this commit does, then a tile: *Quick pass* (main logic
   only), *Deep dive* (every file in the reading order) or *Skip commit*.
3. The developer reads the code in their editor and replies with notes, or *Looks fine*.
4. Respond briefly: *"You caught X. I'd add Y."* Use `references/review-guide.md`. The same
   reply carries the 2 questions about the commit, each with a *Skip* option, as one tile call.
5. In the next reply, give the explanations for the answers, then the findings tile: *Fix after
   review / Accept / Discuss*. Then update the card with both sets of findings.

**3. Wrap-up.**
1. List the collected fixes and structure notes, and apply them only after the developer
   approves. Each fix is its own commit, or a fixup into the commit it belongs to.
2. Ask the developer to answer three questions in their own words: what changed, why it is
   safe, and what happens if it is wrong.
3. Record those answers in the artifact and set the verdict: **Ready** or **Needs fixes**.

## Red flags: stop and correct

- A chat reply longer than about 8 lines, or more than one tile in a reply
- Giving your findings before the developer has shared theirs
- A finding about style, formatting or taste
- A reading order that starts with helpers or utilities
- Running the test suite, or editing code before the wrap-up
