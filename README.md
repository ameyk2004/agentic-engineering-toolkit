<p align="center">
  <img src="assets/banner.png" alt="Agentic Engineering Toolkit" width="100%">
</p>

# Agentic Engineering Toolkit

Agent Skills for Claude Code that keep the engineer in charge.

## Install

Run these two lines inside Claude Code:

```
/plugin marketplace add ameyk2004/agentic-engineering-toolkit
/plugin install engineering@agentic-engineering-toolkit
```

Then run `/reload-plugins` and type `/engineering:` to see the skills.

Update: `/plugin marketplace update agentic-engineering-toolkit` · Remove: `/plugin uninstall engineering@agentic-engineering-toolkit`

## Skills

### `/engineering:design-discussion`

Design a feature yourself, with an AI that asks, explains and reviews instead of deciding for you. It writes no code. It ends in one spec (problem, diagrams, code design, build plan, test plan) that any model can build from.

```
/engineering:design-discussion let's design rate limiting for our API
```

- Questions are short tiles you click, not essays.
- You design first. The AI proposes only when you ask.
- Designs are checked against real standards (RFCs, OWASP, your repo's rules).

<img src="assets/design-discussion-flow.png" alt="The five steps of design-discussion" width="100%">

### `/engineering:visualize`

Draw how a codebase or system works as an editable Excalidraw board, from the real code.

```
/engineering:visualize how does checkout work in this repo
/engineering:visualize HLD of this repo
/engineering:visualize design a URL shortener
```

| | |
|---|---|
| ![system design](skills/visualize/references/examples/system-aws-serverless.png) | ![flow](skills/visualize/references/examples/flow-checkout.png) |

Boards are saved to `diagrams/` in your project. The first run sets up a small renderer once and needs Node 18+ and Python 3.

## Credits

`visualize` bundles icon libraries from the [Excalidraw community collection](https://github.com/excalidraw/excalidraw-libraries). Details: [CREDITS.md](skills/visualize/references/libraries/CREDITS.md).
