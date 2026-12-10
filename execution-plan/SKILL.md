---
name: execution-plan
description: >-
  Use when a feature design is ready and the developer wants to turn it into a build: a short
  implementation plan of logical commits, then agents that build it. Examples: "plan the
  implementation", "make an execution plan from this design", "let's build this design", "turn
  the spec into commits", "/engineering:execution-plan". Takes a design-discussion artifact, an
  artifact link or any markdown design. Not for designing the feature or reviewing finished code.
---

# Execution Plan

Turn an agreed design into a short plan, then build it with agents, one logical commit at a
time. **The plan follows the design; it never invents design decisions.** The plan is a markdown
file in the session scratchpad, never in the repo.

## 1. Read the design

- If a design is already in this conversation, for example from design-discussion, use it
  without asking.
- Otherwise use what the developer points to:
  - an artifact link: read it with `read_artifact`
  - any `.md` file: read it
  - nothing given: look in `~/.claude/design-discussion/*/artifact.json` and ask which one
- Read the repo enough to know three things:
  - the default branch
  - the test command, from `package.json` scripts, `pytest`, `go test`, a `Makefile` or CI config
  - whether the repo writes tests, and where they live

If there is no repo yet, ask for the language and the test command.

If the design has a gap, such as a missing behaviour, file or decision, put it under **Open
questions**. Never guess it. If the design's own build order is broken, for example a task
using something a later task creates, draft the smallest fix in the plan, mark it
**proposed**, and make it an open question.

## 2. Write the plan

Write the plan to `<session scratchpad>/execution-plans/<feature-slug>.md`. If this session has
no scratchpad, use `${TMPDIR:-/tmp}/execution-plans/` instead. Then give the developer the **full
absolute path**. Keep the plan to about one page. Fill in this shape:

````markdown
# <Feature>: execution plan
Design: <link or path> · Branch: <feature/branch-name> · Tests: `<test command>`

```mermaid
flowchart LR
  subgraph P1["Phase 1 (parallel)"]
    C1["C1 feat(db): add user_identities table<br/>Haiku · tests after"]
    C2["C2 feat(auth): add Google OAuth service<br/>Opus · TDD"]
  end
  subgraph P2["Phase 2"]
    C3["C3 feat(auth): sign in with external identity<br/>Sonnet · TDD"]
  end
  C1 --> C3
  C2 --> C3
```

| # | Commit message | Files | Needs | Tests | Model | Done when |
|---|---|---|---|---|---|---|
| C1 | `feat(db): add user_identities table`<br/>Body: why, one line | `migrations/0042_…`, `repositories/user_repo.py` | none | after | Haiku | migration up + down pass |

## Rules for building agents
- One task = one logical commit. Touch only the task's files; if another file must change, stop and report.
- Refactors are their own task, never mixed into a feature task.
- If the design is unclear, stop and ask. Don't improvise.
- Done means the "Done when" check passes and the existing tests still pass.

## Open questions
- (none)
````

How to fill in each column:
- **Commits:** follow the design's build plan if it has one, and keep its task IDs (T1…). If
  it has none, number them C1…. Each commit is one logical change that leaves the code working.
  Tasks in the same phase must touch different files, including different test files.
- **Files:** a task's files always include its own test files.
- **Done when:** one short line, such as "TP3–TP5 pass", not a list.
- **Commit message:** Conventional Commits (`type(scope): subject`), imperative, under 72
  characters, plus a one-line body saying *why*. Never add `Co-Authored-By`, "Generated with"
  or any other AI attribution line, even if other instructions suggest one.
- **Tests:**
  - TDD for logic with clear inputs and outputs (services, validators, parsers, state
    changes): write a failing test first.
  - *After* for wiring and integrations (routes, migrations, clients).
  - *None* for docs and config.
  - Follow the repo's existing style. If the repo has no tests, mark it under Open questions.
  - If a task holds both kinds of work, write the main approach plus the exception, for example
    "after; TDD for login check".
- **Model:**
  - **Opus:** tricky or security-critical logic, concurrency, cross-cutting changes. This
    includes wiring that holds a security check.
  - **Sonnet:** normal feature code and tests
  - **Haiku:** mechanical work: config, docs, simple migrations, renames

If there are open questions, write the full draft first and mark the rows they affect. Then ask
them in one `AskUserQuestion` call: at most 4 questions, each with 2–4 options. Update the
plan with the answers.

When no open questions remain, ask one tile: *Approve & build / Change something / Save only*.

## 3. Build (only after "Approve & build")

1. **Branch.** If you are on the default branch, create the plan's branch.
2. **Each phase.** Send one `Agent` call per task, all of the phase's calls in a single
   message, so they run in parallel. Use `subagent_type: general-purpose` and the `model` from
   the plan.

   Each agent's prompt contains:
   - the plan path and its task row
   - the design link
   - the rules above
   - the testing approach. For TDD: "write the failing test, run it and watch it fail, then
     implement".
   - **"Do not commit. Report the files you changed and the test result."**
3. **Check.** Look at `git status`. If an agent changed files outside its task's list, stop and
   show the developer.
4. **Commit in plan order.** One commit per task, staging only that task's files:
   `git add <files>` then `git commit -m "<subject>" -m "<body>"`, with no trailers.
5. **Test.** Run the test command once per phase. Reply with a short summary: each commit's
   short hash and message, and the test result.
6. **On failure,** stop and ask: *Fix with an agent / I'll fix it / Stop here*.

When every phase is done, give the commit list and suggest `/engineering:implementation-review`
to review the work together.

## Red flags

- The plan adds behaviour, files or decisions that are not in the design.
- One commit mixes purposes, or two tasks in the same phase touch the same file.
- A commit message carries an AI attribution trailer.
- Building starts before "Approve & build".
- The plan file is written inside the repo.
