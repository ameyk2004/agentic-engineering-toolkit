---
name: execution-plan
description: >-
  Use when a design is ready to build: turn it into a short plan of logical commits, then build
  it with agents. "plan the implementation", "let's build this design", "turn the spec into
  commits". Not for designing or reviewing.
---

# Execution Plan

Turn an agreed design into a short plan, then build it with agents, one logical commit at a
time. **The plan follows the design; it never invents design decisions.** The plan is a markdown
file in the session scratchpad, never in the repo.

**How it should feel.** The developer always knows where we are, why you are asking, and what
happens next, and approves only what they have seen.

## Ground rules

1. **Signpost every reply.** Start with one line, such as `**Stage 2 of 3 · Plan**` (the stages
   are Read the design, Plan, Build). When you wait for the developer, end with one line on what
   happens after they answer. Before long work (reading the repo, running agents, running
   tests), say in one line what you are about to do and roughly how long it takes.
2. **Questions are tiles that stand on their own.** Use `AskUserQuestion`, one call per reply,
   at most 2 questions per call, 2–4 options in total. The question dialog can hide your earlier
   text, so each question says what it is about and why it matters for the build. Every option
   says what choosing it leads to. A question about a fact or a decision always has a *Not sure
   yet* option: the task it affects is then built with a safe default that is marked as
   provisional in the plan, or held back if no safe default exists.
3. **Show it, then ask.** Never ask for approval of something the developer has not seen in this
   reply. Show the plan itself in the chat (below), and put its commit table in the *Approve &
   build* option's `preview` so it stays visible while the question is open.
4. **Plain words, short chat.** Short sentences; explain a term the first time it appears. Keep
   replies to about 10 lines, not counting the plan shown for approval.

Start with at most 3 lines: you will read the design, write a short plan of commits for the
developer to approve, and only then let agents build it, one commit per task.

## 1. Read the design

- If a design is already in this conversation, for example from design-discussion, use it
  without asking.
- Otherwise use what the developer points to:
  - an artifact link: if a `~/.claude/design-discussion/*/artifact.json` has the same slug,
    read the `body.html` beside it (the design without the page's CSS, far smaller); otherwise
    read it with `read_artifact`
  - any `.md` file: read it
  - nothing given: look in `~/.claude/design-discussion/*/artifact.json` and ask which one, with a
    tile listing each design by name and a *Paste a link instead* option. Read the chosen one's
    `body.html`.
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
- Any choice the design and plan don't cover (an edge case, a default, an error path, a limit)
  is a decision, not just code: make the smallest safe choice and list it in your report.
- Done means the "Done when" check passes and the existing tests still pass.

## Open questions
- (none)

## Decisions made during the build
- (none yet)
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
them as tiles, 2 per reply, the ones that block the most tasks first. Update the plan with the
answers.

When no open questions remain, **show the plan in the chat**: the phases in one line each
(which tasks run in parallel), the commit table (#, commit message, tests, model, done when),
and any task built on a provisional default. Then ask one tile:
- *Approve & build*: agents start on phase 1, and nothing is committed until a phase passes.
- *Change something*: say what to change, and the plan is updated and shown again.
- *Save only*: keep the plan file to build later, with nothing built now.

## 3. Build (only after "Approve & build")

1. **Branch.** If you are on the default branch, create the plan's branch.
2. **Each phase.** Send one `Agent` call per task, all of the phase's calls in a single
   message, so they run in parallel. Use `subagent_type: general-purpose` and the `model` from
   the plan.

   Each agent's prompt contains:
   - the plan path and its task row
   - where the design is: the path of its `body.html` or `.md` file (the link only when there is
     no local file), and which sections this task needs, such as "Code design" and "Flow B"
   - the rules above
   - the testing approach. For TDD: "write the failing test, run it and watch it fail, then
     implement".
   - **"Do not commit. Report the files you changed, the test result, and a list headed
     'Decisions': every choice the design and plan didn't cover, each as what you chose, the
     other option, and why. Write 'Decisions: none' if there were none."**
3. **Check.** Look at `git status`. If an agent changed files outside its task's list, stop and
   show the developer. Read the diff for choices an agent made but didn't list, and add them.
4. **Decisions.** If the phase has any, stop before committing and show them in the chat: one
   line each, with the task, what was chosen, the other option and why. Then ask, one question
   per decision (2 per reply): *Keep it* / *Change it* (say what; an agent redoes that task) /
   *Back to design* (stop the build; it goes to design-discussion) / *Not sure yet* (keep it for
   now; the review asks again). Record every answer under "Decisions made during the build" in
   the plan file, with the task and the answer.
5. **Commit in plan order.** One commit per task, staging only that task's files:
   `git add <files>` then `git commit -m "<subject>" -m "<body>"`, with no trailers.
6. **Test.** Run the test command once per phase. Reply with a short summary: each commit's
   short hash and message, the test result, the decisions settled, and "Next: phase N" (or "All
   phases done").
7. **On failure,** stop. First show what failed: the task, the failing test or error in a few
   lines, and your best reading of the cause. Then ask: *Fix with an agent* (a new agent gets
   the error and the task row) / *I'll fix it* (you wait, then rerun the tests) / *Stop here*
   (commits so far stay; nothing else runs).

When every phase is done, give the commit list and the plan path, and suggest
`/engineering:implementation-review` with that plan path, so the review sees the decisions made
during the build.

## Red flags

- The plan adds behaviour, files or decisions that are not in the design.
- A phase committed with decisions the developer hasn't seen, or an agent report with no
  "Decisions" list.
- One commit mixes purposes, or two tasks in the same phase touch the same file.
- A commit message carries an AI attribution trailer.
- Building starts before "Approve & build", or approval is asked for a plan not shown in the chat.
- A reply has no stage line, or waits for the developer without saying what happens next.
- A question that would not make sense to someone who sees only the question dialog, or a
  fact or decision question with no *Not sure yet* option.
- The plan file is written inside the repo.
