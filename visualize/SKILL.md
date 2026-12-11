---
name: visualize
description: Use when the user says /visualize, or asks to visualize, diagram, draw, map out or "show me" a flow, request path, API call chain, data flow, system design, architecture, cloud or Kubernetes deployment, data pipeline, state machine, or how the components of a codebase connect — including "explain the flow of X" in a repo and "design X" system-design questions. Produces an editable Excalidraw board (.excalidraw + PNG) in a clean hand-drawn whiteboard style, never generic AI-looking boxes.
---

# visualize

Draw the board that answers ONE question about how pieces talk to each other:
real requests on every arrow, failure outcomes visible, color only where it
means something, one landscape screen. The board is the answer; keep chat
short. You write a short Python spec; the engines lay it out, bind arrows,
measure text and lint — you never hand-compute pixel coordinates for graphs.

`$V` = this skill's base directory. Scripts: `$V/scripts`, guides: `$V/references`.

## 1. Scope — one question, then the detail level

Pin the question (which flow, from where to where). Don't ask about kind or
level up front; decide, and say what you chose in the reply's first line
("L1 HLD system board — say 'more detail' or 'LLD' to go deeper"). Ask only
when the scope itself is ambiguous (two different flows match): then ask one
`AskUserQuestion` tile whose options each name a flow and say what its board would show.
Before tracing a large repo, say in one line what you are about to trace.

**Level = what may appear** (never more decoration — more real facts):

| level | name | content | `System(level=)` |
|---|---|---|---|
| L1 | **HLD** | ≤7 boxes, happy path, verb-only labels (`POST /orders`), no tech/notes/stores detail | hides tech + notes |
| L2 | overview | + main stores named, `tech`, the one failure that matters | + tech |
| L3 | design review | + major failure outcomes, record notes, short why-notes | + notes |
| L4 | **LLD** | + gates: TTLs, limits, fields, ordering, per-branch codes, `detail=` lines | + detail lines |
| L5 | forensic zoom | ONE handler/function, every branch, file:line on the board | flowchart allowed |

**The user's words decide first:**

| they say | level |
|---|---|
| "HLD", "high level", "overview", "big picture", "30-second", "for a PM / exec / newcomer", "context diagram" | **L1** |
| "architecture", "design X", "how is X built" (no depth cue) | **L2** |
| "LLD", "low level", "detailed", "in depth", "with fields/tables/TTLs", "for implementation / code review" | **L4** |
| "deep dive into <function>", "zoom into", "every branch", "why does X fail" | **L5** |
| "HLD and LLD" | two boards: L1 + L4 |
| "simpler" / "less detail" · "more detail" (on an existing board) | one level down · up |

**Nothing said → you choose by the question's breadth:** whole system/repo →
L2 · one feature or request end to end → L3 · one handler, bug or decision
cluster → L5. Then sanity-check the size: >15 components at that level →
drop a level or split into frames; a board that answers the question with
3 boxes → raise a level.

## 2. Gather facts

- **Repo** — trace before drawing: entry point → follow calls until the flow
  ends. Collect participants that cross a boundary, hops in order (method +
  path, table, topic, cookie), branches that change the path, real values
  (status codes, keys, TTLs, fields written), file:line for key hops. Every
  label comes from code you read; an inferred hop gets `?` + `tone="muted"`.
- **Conceptual** ("design a URL shortener") — use specific standard labels
  (see `references/system-design.md` recipes) and add `(conceptual)` to the title.

## 3. Pick the kind (never default to a flowchart)

| the question | kind | engine | read first |
|---|---|---|---|
| "how is X built / design X / architecture of this repo" | **system** | `System` auto layout, tier columns | `references/system-design.md` |
| "what happens when the user does X" (one feature, end to end) | **flow** — composed one-screen loop | `System` grid mode (`at=`) | `references/flow-guide.md` |
| order of calls for one request, retries, timeouts | **sequence** | `Sequence` | — |
| where data/state lives for the user; attack scenes | **scenario** | `Doc` + `card` + icons, or `Sequence` | `references/scenarios.md` |
| lifecycle / status transitions | **state** | `System` (states as nodes, triggers on edges) | — |
| related concepts, tradeoffs | **map** | `System` with `numbered=False` | — |
| "every branch", L5 zoom, explicit flowchart | flowchart | `flow.Flow` | `references/flow-guide.md` |

**Flow or sequence?** Flow when the journey crosses ≥3 components and what
matters is what changes (records written, screens, state words, the return
to the user). Sequence when what matters is ORDER between 2–5 participants:
retries, timeouts, races, who waits for whom.

"Explain X" in an unfamiliar repo → a system board for orientation, then a
flow or sequence of the main path, as two frames/files. **Budget: one screen
— ≤ ~2400×1300, landscape, 6–15 components** (a sequence: ≤ ~12 messages per
frame). Over budget → split by phase or path (two frames side by side, or two
files); never shrink text.

**C4 zoom ≠ detail level.** A C4 *context* board (zoom) can still be L2
(with tech lines). The level controls how much detail each element carries.

## 4. Start from the closest example (read the .py, it's cheap)

`$V/references/examples/` — each `.py` is a complete, idiomatic build script
with its `.png` result. Open the PNG only if you need the look.

| example | shows |
|---|---|
| `system-url-shortener.py` | system design, zones, W/R step prefixes; ONE spec → HLD / L3 / LLD (`--level 1`, `3`, `4`; see the three PNGs) |
| `system-aws-serverless.py` · `system-k8s-deployment.py` · `system-data-pipeline.py` | cloud / k8s / data-platform icons |
| `architecture-online-boutique.py` | architecture traced from a real repo (gRPC methods on edges) |
| `c4-context-ride-hailing.py` | C4 context zoom: the system as one box, ≤7 nodes |
| `flow-checkout.py` · `flow-refund.py` | composed flows: card, state words, record notes, UI screenshot, return loop |
| `sequence-http-caching.py` · `sequence-payment-retry.py` | sequences: conditions, side work, retry block |
| `sequence-webhook-replay-attack.py` | attack scene |
| `scenario-multi-device-sync.py` | user-perspective scenario with environment cards |
| `state-order-lifecycle.py` · `map-caching-strategies.py` | state machine · concept map |

## 5. Write the spec → `diagrams/.src/<name>.py`

Output goes to `diagrams/` at the repo root (or the repo's docs/diagrams
folder, or where the user says); run viz.py from the repo root. Find icons
with `python3 $V/scripts/icons.py kafka "load balancer" postgres` (never read
the library files). Header for every script — write the skill's real
absolute path where it says `$V`:

```python
import sys; sys.path.insert(0, "$V/scripts")
from system import System          # graphs: system / flow / state / map
from excal import *                # Doc, Sequence, out(), tones, MONO …
```
Save with `.save(out("name"))` → `diagrams/name.excalidraw` (or argv[1]).

**System** (auto layout — order of declaration = visual order):
```python
s = System("Title", level=3, numbered=True, spacing=1.0)   # tier columns; direction="down"|"right" = ELK for pipelines
s.zone("vpc", "VPC · us-east-1", parent=None)        # dashed trust/network boundary
s.node("api", "Orders API", kind="service", zone="vpc", tier=None, level=1,
       tech="Go · 6 pods", note="stateless", icon=None)  # kind → icon + tier column
s.edge("api", "db", "INSERT order", async_=False, tone=None, step="W2", detail=None, via=None)
s.edge("rs", ["p1", "p2", "p3"], "creates")        # fan-out: one label, one step; dst may be a zone id
s.render().save(out("orders"))                     # render() prints check() results; viz shows them
```
- **Tiers** (columns, left → right): 0 clients · 1 edge (dns cdn waf lb) ·
  2 gateway · 3 services/workers · 4 async (queue topic stream) · 5 data
  (db cache bucket search) · 6 external (payment email sms push idp).
  `tier=` overrides; crowded service tiers spread by call depth.
- **One spec, every level:** `level=N` on a node/edge/zone = the lowest level
  it appears at. Mark details `level=2`/`level=4` and the same script gives
  the HLD (`System(level=1)`, ≤7 boxes) and the LLD (`level=4`).
- Two calls between the same pair merge into one arrow with stacked labels,
  each keeping its own `step=`. `via="top|bottom|left|right"` forces a
  detour channel (any mode). State machines: `s.initial("start")`,
  `s.final("done", "DELIVERED", tone="ok")`, self-loop `s.edge("a", "a", "retry")`.
- kinds: client user users browser mobile · cdn dns lb waf gateway · service
  api worker function container pod · queue topic stream · db sql nosql cache
  store bucket search warehouse · external auth email sms push … (`icons.py --kinds`).
- Logos: a brand that is the FIRST token of `tech` ("Postgres 16", "Kafka ·
  12 parts", "S3") becomes the node's logo; a language logo only when it
  distinguishes nodes. `icon=None` removes one.
- Tones: `err` = failure or the gotcha, `ok` = success, `blue` or `muted` =
  a normal alternative branch ("recipient offline → push").

**Grid mode** (composed flows — every node gets `at=(col,row)`; think in
cells, leave a cell empty rather than cramming):
```python
s = System("CHECKOUT", style="section")              # orange caps title
s.card("shop", "Mac · Chrome   Shop SPA", at=(0,1), logo="googlechrome", button="Pay $42", caption="lands back here")
s.node("cart", "Cart check", at=(1,1))
s.state("valid", "Cart VALID", tone="ok", at=(1,0))  # colored state word; arrows leave from it
s.image("page", "checkout.png", at=(2,0), w=480, caption="pay.example.com /c/cs_123")
s.node("psp", "Payment provider", at=(3,0), badge=("Paid", "ok"))
s.record("cart", "WRITE orders", "order_id · cart_id · amount\nstatus = PENDING")   # side="auto"
s.steps("refund", ["validate", ("UPDATE payments", "status = REFUND_PENDING"), "call the provider"])
s.note("psp", "card data never touches our servers")
s.edge("shop", "cart", "POST /checkout", detail="{ cart_id, Idempotency-Key }")
s.edge("psp", "shop", "302 /orders/{id}", via="bottom")   # return loop under everything
s.outcome("order PAID — receipt emailed", tone="ok", near="shop", detail="retries are no-ops")
```
`side=` for record/steps/note: `auto` (a side no arrow uses) · `above` ·
`below` · `left` · `right`. `note(..., tone="err")` for failure notes.
Flows number only explicit `step=`. Long requests read best as the label +
`detail=` (flags, headers, TTLs) — never paragraphs on an arrow.

**Sequence** (`d = Doc()` first; `gap="auto"` fits each lane pair to its labels):
```python
q = Sequence(d, 0, 0, "Title", ["Client", ("Attacker", "err"), ("API", None, "logo-slug")])
q.msg("Client", "API", "GET /x", sub="If-None-Match: v7", tone=None, note="IF unchanged", note_tone=None)
q.ret("API", "Client", "304")                    # dashed response
q.side("Client", "stores body", arrow_to="etag = v7", side="left", tone=None)
q.divider("PHASE 2 — retry"); q.begin_block("ATTACK — replay", tone="err"); …; q.end_block()
box = q.finish()                                 # last; returns the frame Box
```
More than ~12 messages → a second `Sequence(d, box.right + 80, 0, "… (2/2)", same participants)`
beside the first: two landscape frames beat one tall strip.

**Doc** (free boards: scenarios, custom): `frame` · `box` · `card(x,y,w,header,body)` ·
`panel(x,y,title,body)` (title + mono body, e.g. a service and what it keeps) ·
`store(x,y,label,schema=)` · `queue` · `boundary` · `code` · `text`/`note` ·
`logo(name,…)` · `image(path,…)` · `connect(a, b, label, from_side=, to_side=, async_=)`
(binds arrows) · `icons.draw(d, ref, x, y, size)` · tones `ok err warn blue muted`.

## 6. Build, lint, look — one command

```bash
python3 $V/scripts/viz.py diagrams/.src/<name>.py      # build + lint + PNG
```
- It prints `check:` (model problems) and `lint:` (layout problems). Fix
  every ERROR and WARN by changing the spec — not by nudging coordinates.
- **Over budget / too wide** → in this order: drop detail to its level
  (`level=` marks), shorten labels (move facts to `detail`/`note`), adjust
  `tier=`, `spacing=0.85`, then split into two frames/files.
- When lint and check are clean, view the PNG **once**. For a close look at
  one region use `python3 $V/scripts/render.py diagrams/<name>.excalidraw --crop x,y,w,h`
  (no rebuild; writes to a temp dir).
- Review as the engineer who owns the code: answer the board's question
  from the canvas alone; every red/green outcome traces to a visible check;
  the main failure is followable with a finger; cut anything added "for
  completeness". Stop after 3 passes at most.

If render says the renderer isn't set up: `bash $V/scripts/setup.sh` once
(node + python3). If that can't run, deliver the .excalidraw and say so.

## 7. Deliver

Reply briefly: first line = kind + level you chose and how to change it
("L3 flow — say 'HLD' for a simpler board or 'LLD' for fields and TTLs");
the `.excalidraw` path (VS Code *Excalidraw* extension or excalidraw.com) and
PNG path; 3–6 lines walking the board with `file:line`
for key hops; anything marked `?` or left out. Offer
`python3 $V/scripts/clipboard.py <file>` to paste onto an existing board.

Principles, palette and the "avoid" list: `references/style-guide.md`.
