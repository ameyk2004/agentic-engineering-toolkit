# How to draw

The goal is not a look. It is to let someone **see how the pieces talk to
each other** — who calls whom, with what, in what order, what happens when it
fails — faster than reading the code.

## Principles

1. **One question per board.** "What happens when a customer pays?" "How does
   a click reach the warehouse?" Two questions → two frames.
2. **Every arrow is a real interaction.** Label what travels: `POST /orders`,
   `gRPC GetQuote`, `SET cart:<id> TTL 24h`, `publish order.paid`. Never
   "sends data", "calls service", "uses".
3. **Draw the hops that cross a boundary** — process, network, storage,
   queue, trust. Skip internal function calls unless one is the point.
4. **Show what changes the path.** Failure outcomes (409, cache miss, retry,
   timeout) are often what the reader came for. Green = success, red = failure.
5. **Make mechanics visible.** Solid = request/response, dashed = async
   (queue, event, webhook, replication). Stores are cylinders, queues are
   slotted boxes, trust boundaries are dashed zones. Number the main path.
6. **Name where state lives** — rows, cache keys, cookies, files, cursors —
   in monospace, with TTL/keys when they matter.
7. **Less, but exact.** A box label is 1–3 words; facts go in `tech`, a note
   or a record note. Cut every box with no labelled arrow worth keeping.
8. **One screen, landscape.** ≤ ~2400×1300, 6–15 components. Bigger → split
   by phase or path into separate frames. Never shrink text to fit.

## Visual feel (baked into the scripts — don't restyle)

Ink `#1e1e1e`, stroke 2, roughness 0, no fills, Excalifont; monospace for
payloads, keys and stored values; 20px grid; generous spacing. Logos and
library icons where a real product or a well-known component appears (a
browser, Kafka, S3, a load balancer) — they make boards scannable; never on
things with no identity.

| color | meaning |
|---|---|
| green `#2f9e44` | success, 2xx, valid, exists |
| red `#e03131` | failure, 4xx/5xx, missing, attacker, the gotcha |
| orange `#f08c00` | section title (CHECKOUT), one environment card |
| blue `#1971c2` | client/device environment, external third party |
| muted `#868e96` | boundaries, notes, optional, inferred `?` |

## Avoid (the generic "AI diagram" look)

- Filled pastel boxes, gradients, shadows, emoji, icon soup.
- Uniform grids of same-sized cards that hide how things connect.
- Long chains that make a tall or very wide strip — use tiers or a loop.
- Paragraphs in boxes; title + subtitle + summary banners; legends.
- Flowchart diamonds for ordinary flows — use colored state words.
- Unlabelled arrows; arrows that pass through boxes or text.
