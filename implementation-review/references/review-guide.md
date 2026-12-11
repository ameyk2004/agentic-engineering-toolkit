# How to review a commit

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
changes, and say that you skipped them.

For each stop in the reading order, give:
- the file, plus the function or rough line range
- one line of *what to look for here*, as a pointer and not an answer. For example: "What has
  already happened by the time `state` is compared?"

*Quick pass* covers stops 1–2. *Deep dive* covers all of them.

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
