<p align="center">
  <img src=".github/images/banner.png" alt="Agentic Engineering Toolkit" width="100%">
</p>

# Agentic Engineering Toolkit

**Claude Code skills for AI-assisted development where the engineer stays in charge.** Plan, build and review every feature with AI, without turning into a spectator or shipping code you never understood.

## Why

AI can now plan, write and review a whole feature. Hand it all three phases and you are approving, not engineering. The evidence points the same way: in an [Anthropic trial](https://www.anthropic.com/research/AI-assistance-coding-skills), developers who learned a library with AI scored 17% lower on a comprehension test, and [METR](https://metr.org/blog/2025-07-10-early-2025-ai-experienced-os-dev-study/) found experienced developers were 19% slower with AI while believing they were 20% faster.

This toolkit keeps you in all three phases, with the right split of work between you and the AI:

<p align="center">
  <img src=".github/images/hld-three-phases.png" alt="Three phases: Plan led by you, Build led by AI, Review by you and AI together" width="100%">
</p>

## The three skills

| Phase | Skill | Who leads | Why it matters |
|---|---|---|---|
| **1. Plan** | `/engineering:design-discussion` | **You** | You propose the design and AI asks, explains and checks it against real standards. No design is accepted blindly. Ends in one spec. |
| **2. Build** | `/engineering:execution-plan` | **AI**, after you approve | The spec becomes a plan of logical commits. Parallel agents build it, one clean commit per task, with the right model for each. |
| **3. Review** | `/engineering:implementation-review` | **You and AI** | You read the code commit by commit, AI catches what you missed, and everything is checked against the design before merge. |

A typical run:

```
/engineering:design-discussion  let's design rate limiting for our API
/engineering:execution-plan     let's build this design
/engineering:implementation-review  review my branch against the design
```

<p align="center">
  <img src=".github/images/workflow-handoff.png" alt="What each skill hands to the next: design spec, plan of commits, branch, verdict" width="100%">
</p>

## <img src=".github/images/excalidraw-logo.svg" alt="Excalidraw" height="30" align="center"> `/engineering:visualize`: real Excalidraw diagrams from your code

Ask for a diagram of any flow, request path or architecture and get an editable **Excalidraw** board (`.excalidraw` plus a PNG), drawn from the code in your repo. Open it on [excalidraw.com](https://excalidraw.com), move a box, and the arrows follow. It works in every phase: map the current code while planning, sketch a system design, or explain a commit during review.

```
/engineering:visualize how does checkout work in this repo
/engineering:visualize HLD of this repo
/engineering:visualize LLD of the refund flow
/engineering:visualize design a URL shortener
```

| | |
|---|---|
| ![system design](skills/visualize/references/examples/system-aws-serverless.png) | ![flow](skills/visualize/references/examples/flow-checkout.png) |
| ![sequence](skills/visualize/references/examples/sequence-payment-retry.png) | ![scenario](skills/visualize/references/examples/scenario-multi-device-sync.png) |

- **Reads the code first** and draws only what it found. Guesses are marked.
- **Detail on request:** say *HLD* for a 30-second overview, *LLD* for fields and error codes, or *deep dive* for one function.
- **Self-checking:** a built-in lint catches overlaps, arrows through text and broken bindings before you see the board.

Boards are saved to `diagrams/` in your project. The first run builds a small offline renderer once and needs Node 18+ and Python 3. The two phase diagrams above were drawn with this skill. Not affiliated with Excalidraw.

## Install

Run these two lines inside Claude Code:

```
/plugin marketplace add ameyk2004/agentic-engineering-toolkit
/plugin install engineering@agentic-engineering-toolkit
```

Then run `/reload-plugins` and type `/engineering:` to see the skills.

Update: `/plugin marketplace update agentic-engineering-toolkit` · Remove: `/plugin uninstall engineering@agentic-engineering-toolkit`

## Credits

`visualize` bundles icon libraries from the [Excalidraw community collection](https://github.com/excalidraw/excalidraw-libraries). Details: [CREDITS.md](skills/visualize/references/libraries/CREDITS.md). The Excalidraw logo is from [Simple Icons](https://simpleicons.org).
