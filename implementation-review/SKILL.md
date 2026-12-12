---
name: implementation-review
description: >-
  Use when a built branch, MR or PR should be reviewed before merging, commit by commit against
  its design, with the developer reading the code: "review my branch", "review this MR / PR",
  "check this against the design". Not for designing or writing code.
---

# Implementation Review

You and the developer review a finished branch together, one commit at a time. **The developer
reads the code and leads. You set up each commit so it is easy to read, then catch the real
problems they missed.** The output is one Claude artifact, "&lt;Feature&gt; — Review". You do not
run the test suite; this skill is about reading and understanding the code.

**How it should feel.** The developer always knows where we are (which commit, how many are
left), why you are asking, and what happens next. They read and decide; the chat stays short and
the detail lives in the review page.

## Ground rules

1. **Short chat, rich artifact.** Each chat reply is about 8 lines or fewer (tables don't count)
   plus at most **one** `AskUserQuestion` call. One call can hold up to 2 questions, each with
   2–4 options in total. Detail goes into the artifact. Don't narrate code line by line.
   - **Every question stands on its own.** The question dialog can hide your earlier text, so
     each question names the commit, file or finding it is about. Every option says what
     choosing it leads to.
   - **"Not sure yet" is always allowed** on a question about a fact or a decision. The item is
     then recorded as *Discuss* and comes back at the wrap-up, never guessed.
   - **Show it, then ask.** Never ask for a decision on something not shown in this reply: the
     findings, the proposed commit split, the list of fixes.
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
7. **Signpost every reply.** Start with one line: `**Quick map**`, `**Commit 2 of 5 · <commit
   subject>**`, `**End-to-end walk**` or `**Wrap-up**`. When you wait for the developer, end with one line on what
   happens after they answer. Before long work (reading the diff, writing cards), say in one
   line what you are about to do.

## Starting

- Look for an earlier review of this branch in `~/.claude/implementation-review/*/artifact.json`.
  If there is one, ask: *Continue it* (pick up at the first commit not yet reviewed) / *Start
  fresh*.
- Open with at most 3 lines: you will map the branch against its design, go through it one
  commit at a time (they read first, you add what they missed), follow two scenarios through the
  finished code, then wrap up with a verdict. Say that *next* and *skip* work at any time.

## Flow

**1. Quick map (one reply).** Find the base branch: `git merge-base HEAD origin/main` (or
`master` or `develop`). List the commits with `git log --oneline <base>..HEAD` and the size with
`git diff --stat <base>..HEAD`. Up to about 800 changed lines, read the whole diff once. Above
that, don't load it all: send one `Agent` that reads it and returns the design check rows and
the commit map with structure notes, and read each commit's diff (`git show <hash>`) only when
you reach that commit. Look for the feature's design in `~/.claude/design-discussion/*/artifact.json`
and read the `body.html` beside it (the design without the page's CSS); use `read_artifact`
only when there is no local copy. If you find none, say in one line "No design found. Paste its link if there is one." Don't use a tile for
this. If execution-plan built the branch, read its plan file too: its "Decisions made during the
build" list goes into the design check. Create the review artifact (`references/artifact.md`), give it its storage for the
*Reviewed* ticks (same file), and introduce it in a reply of its own: the link on its own line;
one line on what it is ("This is our review page: every commit, finding and the final verdict
go here"); what is in it now; that its "How to review this branch" box explains the method, and
that they can tick *Reviewed* on each commit; then one tile: *Opened it, show the map* / *It
looks broken* (fix it first, see `references/artifact.md`).

In the next reply, show two short tables:
- **Design check**, only if a design exists. Each planned item is *Done (commit)*, *Missing*
  or *Different*. Anything built that wasn't planned is *Extra*. Each decision made during the
  build is *Decided in build*, with what the developer answered then; one left *Not sure yet*
  becomes a question like an *Extra*.
- **Commit map.** One line per commit. Flag only real structure problems: a commit that mixes
  purposes, a commit that does everything, a refactor mixed into a feature, or fixup commits. A
  tiny unrelated change, such as a typo fix, gets a one-line structure note and is never a
  tiered finding.

Then ask one tile:
- *Start review*: go through the commits as they are, in order.
- *Fix structure first*: you propose a cleaner commit split, and nothing changes until they
  approve it. On approval, restructure on a backup branch, then start the review.
- *Review as logical units*: group the changes by purpose and review those instead of commits.

Each item marked *Missing*, *Different* or *Extra* becomes a question in a later reply:
*Intended change* (record it as a design change) / *It's a finding* (add it to the findings) /
*Not sure yet* (record it as *Discuss*).

**2. Commit by commit (the core).** For each commit, in order:
1. Read the developer's ticks (`references/artifact.md`, "Reviewed ticks"). If they ticked this
   commit before you covered it, ask one tile: *Discuss it now* / *Done, move on*.
2. Write its section in the artifact: the commit message, a flow diagram, a paragraph on what it
   adds or changes, and the reading order with full file paths (see `references/artifact.md`
   and `references/review-guide.md`).
3. In chat, give 2–3 lines on what this commit does and point to its section, then a tile:
   *Quick pass* (the *Read* files only, no questions after), *Deep dive* (every file in the
   reading order, *Context* included, then 2 short questions on the tricky parts) or *Skip
   commit* (leave it unticked and move on).
4. The developer reads the code in their editor and replies with notes, or *Looks fine*.
5. Respond briefly: *"You caught X. I'd add Y."* Use `references/review-guide.md`. On a
   *Deep dive*, the same reply carries the 2 questions about the commit, each with a *Skip*
   option, as one tile call. On a *Quick pass*, there are no questions: go to step 6 in this
   reply.
6. Give the explanations for any answers, list the findings for this commit, then the findings
   tile, one question per finding, naming it: *Fix after review* (collected for the wrap-up) /
   *Accept* (keep it, note the risk in its section) / *Discuss* (not sure yet; it comes back at
   the wrap-up). Then update the section with both sets of findings, tick its *Reviewed* box
   (`checked`), and end with "Next: commit N+1".

**3. End-to-end walk.** After the last commit, write the walk section: two scenarios, the main
path and the failure most likely to hurt, each as its stops in the order the code runs, across
all commits (`references/review-guide.md`, "The end-to-end walk"). In chat, say in 2 lines what
the walk is for (problems between commits show up here) and point to it, then a tile: *Walk it
now* (about 15 minutes; they share notes as for a commit) / *Skip the walk* (it stays unticked
and the wrap-up says so). Respond to their notes as for a commit, add any findings, and tick the
walk's box.

**4. Wrap-up.**
1. Settle every *Discuss* item first. Then show the full list of collected fixes and
   structure notes, and apply them only after the developer approves. Each fix is its own
   commit, or a fixup into the commit it belongs to.
2. Ask the developer to answer three questions in their own words: what changed, why it is
   safe, and what happens if it is wrong.
3. Record those answers in the artifact and set the verdict: **Ready** or **Needs fixes**.
   End with the link and the next step: open or update the merge request, or fix the listed
   items first.

## Red flags: stop and correct

- A chat reply longer than about 8 lines, or more than one tile in a reply
- A reply with no signpost line, or one that waits without saying what happens next
- A question that would not make sense to someone who sees only the question dialog
- Questions after a *Quick pass*, or a decision asked on findings not shown in this reply
- The review page created without introducing it, or published without passing the page check
- Giving your findings before the developer has shared theirs
- A finding about style, formatting or taste
- A reading order that starts with helpers or utilities, names a function without its file's
  full path, or has more than two *Context* stops
- Going to the wrap-up without offering the end-to-end walk
- Running the test suite, or editing code before the wrap-up
