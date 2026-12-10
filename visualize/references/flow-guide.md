# Flow boards

Two kinds. The **composed flow** is the default for "what happens when…".
The **flowchart** (`scripts/flow.py`) is opt-in: "every branch", an L5 zoom,
or the user literally asks for a flowchart.

## Composed flow (default)

Examples: `examples/flow-checkout.py` (full loop) and `examples/flow-refund.py`
(short, ordered steps). One screen. The happy path told AROUND the canvas as
the components the request visits — a loop, not a strip. What makes it
explain the system without becoming a wall:

- **The client is an environment card** on the left: device · app header with
  a small logo, the button the user presses, a caption ("lands back here").
- **Components, not functions.** A box is a place the request goes, named by
  what it is or does: `Cart check`, `Mark paid`, `Payment provider`.
- **The real request on every arrow**: `POST /checkout`, `302 /c/cs_123`,
  `POST /webhooks/payments`. Flags, headers, TTLs go in `detail=` (muted mono
  line under the label).
- **A record note beside every write**: `s.record(node, "WRITE orders",
  "order_id · cart_id · amount\nstatus = PENDING")`. Same for UPDATE / DELETE.
  This is how the reader learns what changed without a DB cylinder.
- **State words instead of diamonds**: `s.state(…, "Cart EMPTY", tone="err")`
  and `"Cart VALID"` (ok) next to the check, with arrows leaving from the
  word. One failure = a red word or a one-line note, never a second path
  across the canvas.
- **The screen the user sees** as a real screenshot (`s.image`), captioned with
  its URL. Make one with `scripts/snap.py <url-or-html> out.png --selector …`.
- **External parties** (payment provider, IdP, carrier) as boxes with their
  logo and a small result badge (`badge=("Paid", "ok")`), plus a muted note on
  what they own ("card data never touches our servers").
- **Order where it matters**: numbered steps inside a record/notes block
  ("1 validate · 2 UPDATE … · 3 call provider") when ordering is the point.
- **Close the loop**: a return arrow along the bottom (`via="bottom"`) back to
  the card, and a green `s.outcome(...)` line saying what the user now has.

Layout: think in grid cells. Column 0 = client card; the request moves right
along row 1, out to externals on row 0, and returns along the bottom. Leave
an empty cell rather than cramming. 6–10 components. More → split by phase
(CHECKOUT / REFUND), one file each.

## Flowchart (opt-in only)

A flowchart explains **what happens** — not which functions get called. Point
at any step and you can answer: which condition chose this path, what data
moved, which record changed with which fields, what happens on failure.

```
trace the code → MODEL it (flow.Flow) → f.check() → f.render() → viz.py → review
```

| kind | use it for | drawn as |
|---|---|---|
| `start` | the initiating event ("customer clicks Pay", "cron fires") | box + trigger tag |
| `action` | a request or operation, `detail=` for payload | box |
| `decision` | a predicate that chooses a path — label ends with `?` | diamond, labelled exits |
| `data` | read/write/update/delete on a store: `table`, `fields`, `key`, `condition` | record card |
| `artifact` | a token/file/message at ONE lifecycle stage (issued, stored, carried, consumed, revoked) | orange card |
| `end` | a terminal outcome, `tone="ok"` / `"err"` | green / red box |
| `image` | a real UI screenshot | embedded image |

Every node sits in a `lane` (actor/boundary); lanes are columns, the flow runs
down. Every decision exit needs a label. `evidence="file.go:123"` is kept in
the model and drawn at L5. `check()` returns `ERROR:` (unreachable node,
one-exit decision, unlabelled branch, data op with no table) and `WARN:`
(write with no fields, bare function name as a label, dead end, the
call-chain smell) — answer the question a WARN asks; don't delete the node.
Example: the "Place order" model in the `scripts/flow.py` docstring. Keep it to one section — a flowchart over one screen is a sign to zoom further.
