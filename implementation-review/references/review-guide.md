# How to review a commit

## The method: picture, then diffs in order, then one walk

Reading only a commit's diff shows the changed lines but not what calls them, what runs before
and after, or the unchanged code they rely on. Following the whole flow for every commit is too
much reading, and early commits often have no caller yet. So the review uses each where it is
strong, and the review page's "How to review this branch" box says the same:

1. **Picture first.** The commit map, and each commit's diagram before its code, show where the
   change sits in the journey.
2. **Each commit's diff, in the reading order below.** Close reading where the logic is, a skim
   for the rest, and at most two stops of unchanged code for context.
3. **One end-to-end walk at the end.** Two scenarios through the finished code, across all
   commits (see the last section). Problems between commits show up here, once, instead of in
   every commit.

## Reading order: top-down, business logic first

Understand *what the commit does* before *how the small pieces work*.

1. **Main business logic:** the service, use case or core function where this commit's behaviour
   lives. Read it for the high-level flow: steps, decisions and outcomes.
2. **Entry point:** the handler, route, CLI command, consumer or UI action that calls that logic.
   Check that it wires things up correctly: input, permissions, and how it responds.
3. **Data and external calls:** queries, models, migrations, and clients for other services or
   APIs. Check that they do what the logic expects, and how they fail.
4. **Helpers and utilities, last:** by now you know why they exist.
5. **Config, wiring and docs:** skim.

Leave tests out of the reading order. Skip generated files, lockfiles and formatting-only
changes. Name everything left out in one "Left out:" line under the table.

For each stop in the reading order, give:
- **File:** the full path from the repo root, never just a function or class name
- **Function:** the function, or a rough line range
- **How:**
  - *Read*: logic to read closely (stops 1–3)
  - *Skim*: config, wiring, docs and dependency files (stop 5)
  - *Context*: unchanged code the change relies on, such as an existing helper it calls. At
    most two per commit, and only when the change can't be understood without it.
- **Look for:** one line, as a pointer and not an answer. For example: "What has already
  happened by the time `state` is compared?"

*Quick pass* covers the *Read* stops. *Deep dive* covers every stop, *Context* included.

## What counts as a real issue

Raise these, checked against general good practice:

| Area | Examples |
|---|---|
| **Correctness** | Wrong logic, wrong order of steps, missed case from the design, off-by-one, wrong condition |
| **Security** | Missing auth or permission check, unvalidated input, injection, secrets in code or logs, data leaking in errors, missing CSRF or replay protection |
| **Failure handling** | Errors swallowed, no timeout on external calls, partial writes without a transaction, unsafe retries |
| **Design fit** | Code in the wrong layer, duplicates an existing helper, drifts from the design artifact, does more than the commit says |
| **Readability that misleads** | A name that says something different from what the code does, a function doing several unrelated jobs |
| **Commit hygiene** | Message doesn't match the change, unrelated change mixed in, refactor mixed into a feature |

Leave out style, formatting, personal taste, and naming that is merely not your preference.
Linters handle those.

**Tiers**
- **Must fix:** a security hole, data loss or corruption, or required behaviour that is broken
  or missing.
- **Should fix:** a real risk that is likely to bite, such as an unhandled failure, a race, or
  a misleading name.

If you're unsure whether a finding is real, for example because the code may arrive in another
MR, say so inside the finding. Don't invent another tier.

## Responding after the developer's notes

Keep it to about 8 lines, in this order:
1. **Agree:** "You caught X, and that's real because…" Say it plainly, without flattery.
2. **Correct:** if one of their notes isn't an issue, say why in one line.
3. **Add:** findings they missed. Give each a tier, **Must fix** or **Should fix**, and a
   concrete "what breaks" in one sentence, with file and line.

You may hold back **one** Must fix per commit, the one they are most likely to find with a
nudge, and turn it into one of the 2 questions instead (on a *Quick pass* there are no
questions, so state it directly). State every other finding directly.
Put the held-back finding on the card only after they have answered.

## Questions after each commit (Deep dive only)

On a *Deep dive*, ask 2 multiple-choice questions about *why* the code works as it does, not
trivia. Each question names the file or function it is about, so it makes sense on its own. For
example:
- "Why does the callback check `state` before calling Google?"
- "What would happen if this ran outside a transaction?"

Use 2–3 options, one of them correct, and always add *Skip*. When an answer is wrong, explain
the right one in 1–2 lines with the file.

## The end-to-end walk

After the last commit, pick two scenarios: the main path, and the failure most likely to hurt.
Take them from the design's scenarios when there is a design. For each, list the stops in the
order the code runs in the finished branch: file, function, the commit that added or changed it
(or *Existing* for unchanged code), and one line of what to look for. Keep to the lines on the
path: about 6–8 stops for the main path and 2–4 for the failure, about 15 minutes in all.

Point the *look for* lines at what reading one commit at a time can't show:
- a check that ends up in the wrong order once the commits are combined
- a value passed from one commit's code to another's with a different meaning
- a transaction, timeout or error handling that one commit relies on and another drops

Handle the developer's notes on the walk like a commit's: agree, correct, add (see "Responding
after the developer's notes"). Its findings go in the Findings table with "Walk S1" as where.
