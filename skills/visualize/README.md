# visualize — Excalidraw diagrams for Claude Code

A Claude Code skill that turns "explain how X works" or "design X" into an
editable **Excalidraw** board, in a clean hand-drawn whiteboard style:
system-design and architecture views, composed request flows, sequence
diagrams, user-perspective scenarios, attack scenes, state machines and
concept maps. It reads the real code first when there is a repo, and it
draws only what crosses a boundary: real requests on every arrow, failure
outcomes in red, and where state lives.

| | |
|---|---|
| ![system design](references/examples/system-aws-serverless.png) | ![composed flow](references/examples/flow-checkout.png) |
| **System design**: tier columns, zones, cloud icons, numbered paths | **Composed flow**: one-screen loop, state words, record notes, the real UI |
| ![sequence](references/examples/sequence-payment-retry.png) | ![scenario](references/examples/scenario-multi-device-sync.png) |
| **Sequence**: retries, timeouts, conditions | **Scenario**: where state lives, told from the user's side |

More in [`references/examples/`](references/examples/). Every PNG there sits
next to the short Python script that produced it.

## Why it's different

- **No hand-placed coordinates.** The model writes a short spec (nodes,
  edges, zones, levels). Layout is automatic: tier columns for architecture,
  ELK.js for pipelines, a cell grid for composed flows.
- **Real Excalidraw, not a picture.** Arrows are bound to shapes and labels
  to arrows, and composite shapes are grouped. Move a box in Excalidraw and
  everything follows. Excalidraw's own import is run in tests to check that
  the file survives untouched.
- **Accurate text.** Real font metrics measured from the bundled Excalidraw
  fonts (~0.2% width error), so labels don't overflow.
- **A lint that looks before you do.** It checks overlaps, arrows through
  text or boxes, overflowing labels, broken bindings and tiny text. One
  command builds, lints and renders: `scripts/viz.py`.
- **Icons that mean something.** 12 Excalidraw community libraries (system
  design, AWS, GCP, Azure, Kubernetes, data platform, network, C4, people)
  and 90+ brand logos. A brand named in a node's `tech` (Postgres, Kafka, S3)
  becomes its logo. Search with `python3 scripts/icons.py kafka`.
- **Detail on demand.** Say "HLD" for a 30-second overview (L1), "LLD" for
  fields, TTLs and per-branch error codes (L4), or "deep dive into X" for a
  forensic zoom (L5). Say nothing and the level is picked from the question.
- **Token-lean.** A short SKILL.md, guides loaded only for the kind being
  drawn, compact specs, lint-first iteration and a single PNG review.

## Install

This skill lives in `skills/visualize/` of the agentic-engineering-toolkit.
Copy (or symlink) that folder into your Claude Code skills directory:

```bash
git clone https://github.com/ameyk2004/agentic-engineering-toolkit.git
cp -r agentic-engineering-toolkit/skills/visualize ~/.claude/skills/visualize
bash ~/.claude/skills/visualize/scripts/setup.sh   # one-time: offline Excalidraw renderer + ELK (needs node + python3)
```

Install the **Excalidraw** extension in VS Code (`pomdtr.excalidraw-editor`)
to open `.excalidraw` files in the editor, or drag them onto excalidraw.com.

## Use

```
/visualize how does checkout work in this repo
/visualize HLD of this repo
/visualize LLD of the refund flow
/visualize design a URL shortener
/visualize attack scene: what if someone replays a webhook
```

Boards go to `diagrams/` in your repo, and their build scripts go to
`diagrams/.src/`, so you can tweak and regenerate. To paste a board onto an
existing canvas, run `python3 scripts/clipboard.py diagrams/x.excalidraw` and
then press Cmd/Ctrl+V in Excalidraw.

## Layout of this repo

| path | what |
|---|---|
| `SKILL.md` | the workflow the model follows |
| `references/*.md` | per-kind guides: system design, flows, scenarios, style |
| `references/examples/` | reference boards: script + PNG |
| `scripts/system.py` | graph DSL: tier / ELK / grid layouts, bound arrows |
| `scripts/excal.py` | drawing primitives, `Sequence`, Excalidraw JSON |
| `scripts/icons.py` | icon search and placement over libraries and logos |
| `scripts/viz.py`, `render.py` | build, lint, render (Playwright + offline Excalidraw) |
| `tests/` | `python3 tests/test_*.py` |

## Credits & licenses

Excalidraw (MIT) and its fonts are bundled by `setup.sh`. ELK.js is under
EPL-2.0 (`.renderer/ELK-LICENSE.md`). The libraries come from the Excalidraw
community collection (MIT); see `references/libraries/CREDITS.md`. Logos come
from simple-icons (CC0) and are trademarks of their owners.
