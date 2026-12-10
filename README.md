<p align="center">
  <img src=".github/images/banner.png" alt="Agentic Engineering Toolkit" width="100%">
</p>

# Agentic Engineering Toolkit

Claude Code skills to plan, build and review features with AI. You make the decisions, AI assists.

AI can now plan, write and review a whole feature. If you let it do all three, it makes the decisions and you just approve them. These skills turn that around. For each phase of a feature there is one skill. **You make the decisions. AI does the supporting work:**

- **Plan:** you propose the design. AI asks questions, explains the current code and checks your design against standards.
- **Build:** you approve the plan. AI builds it, one clean commit per task.
- **Review:** you read the code. AI catches what you missed.

## Install

Run these two lines inside Claude Code:

```
/plugin marketplace add ameyk2004/agentic-engineering-toolkit
/plugin install engineering@agentic-engineering-toolkit
```

Then run `/reload-plugins` and type `/engineering:` to see the skills.

Update: `/plugin marketplace update agentic-engineering-toolkit` · Remove: `/plugin uninstall engineering@agentic-engineering-toolkit`

## The three phases

<p align="center">
  <img src=".github/images/hld-three-phases.png" alt="Three phases: Plan led by you, Build led by AI, Review by you and AI together" width="100%">
</p>

## The three skills

| Phase | Skill | Who leads | What it does |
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

## visualize

**Editable Excalidraw diagrams, generated from your code.** Run it with `/engineering:visualize`. Ask for a diagram of any flow, request path or architecture and get an editable **Excalidraw** board (`.excalidraw` plus a PNG), drawn from the code in your repo. Open it on [excalidraw.com](https://excalidraw.com), move a box, and the arrows follow. It works in every phase: map the current code while planning, sketch a system design, or explain a commit during review.

```
/engineering:visualize how does checkout work in this repo
/engineering:visualize HLD of this repo
/engineering:visualize LLD of the refund flow
/engineering:visualize design a URL shortener
```

| | |
|---|---|
| ![system design](visualize/references/examples/system-aws-serverless.png) | ![flow](visualize/references/examples/flow-checkout.png) |
| ![sequence](visualize/references/examples/sequence-payment-retry.png) | ![scenario](visualize/references/examples/scenario-multi-device-sync.png) |

- **Reads the code first** and draws only what it found. Guesses are marked.
- **Detail on request:** say *HLD* for a 30-second overview, *LLD* for fields and error codes, or *deep dive* for one function.
- **Self-checking:** a built-in lint catches overlaps, arrows through text and broken bindings before you see the board.

Boards are saved to `diagrams/` in your project. The first run builds a small offline renderer once and needs Node 18+ and Python 3. Not affiliated with Excalidraw.

## Credits

`visualize` bundles icon libraries from the [Excalidraw community collection](https://github.com/excalidraw/excalidraw-libraries). Details: [CREDITS.md](visualize/references/libraries/CREDITS.md).
