# System design & architecture diagrams

Read this when the kind is **system** (architecture, system design, "how is X
built", "design a URL shortener"). Layout is automatic (`system.py` + ELK):
you decide WHAT is on the board and in which order; never place coordinates.

## 1. Pick the zoom (C4) before the nodes

| zoom | shows | nodes | level |
|---|---|---|---|
| **Context** | the system as ONE box, its users, the external systems it talks to | 3–7 | L1 |
| **Container** (the usual "system design") | deployable things: apps, services, DBs, caches, queues, buckets, 3rd parties | 6–15 | L2–L3 |
| **Component** | the parts inside ONE service (handlers, repos, clients) | 5–12 | L4–L5 |

Over 15 nodes → split: one frame per path (write / read), per phase, or per
zoom. Never shrink text to fit.

## 2. Tiers left → right, zones as boundaries

Declare nodes in this order (spec order = visual order):
clients → edge (DNS, CDN, WAF, LB) → gateway → services → async (queue,
stream, workers) → data (cache, DB, object store, search) → external (IdP,
payment, push, email). Wrap trust boundaries in `zone`s: Internet / VPC /
private subnet / third party / k8s namespace. Zones nest (`parent=`). A
zone with one node is noise; drop it.

## 3. Edges carry the design

- Label = verb + protocol/payload, ≤ ~5 words: `POST /urls`, `gRPC GetUser`,
  `GET k → miss`, `SET k  TTL 24h`, `publish click.v1`, `CDC (Debezium)`,
  `presigned PUT`. Never "calls", "uses", "sends data".
- Sync = solid, async (queue, event, webhook, replication) = `async_=True`.
- Number the main path (`numbered=True`). When a system has two stories
  (write vs read, upload vs download), give them separate step prefixes with
  `step="W1"` / `step="R1"` or split into two frames.
- Color only outcomes and the one thing the reader must notice:
  `tone="err"` for the failure / hot spot, `tone="ok"` for the happy result.

## 4. Scale facts go in `tech` / `note`, not extra boxes

`tech` = technology + shape: `Go · 6 pods`, `Postgres 16`, `Kafka · 12 parts`.
`note` = the fact that makes the design work: `stateless — scale ×N`,
`sharded by user_id`, `PK short_code`, `TTL 24h`, `primary + 2 read replicas`,
`p99 < 50 ms`. One replica set = one node + note (not three boxes), unless
replication IS the question.

## 5. Recipes (which nodes + edges)

- **Cache-aside read:** svc → cache `GET k`; svc → db `SELECT … (miss)`;
  svc → cache `SET k TTL`. Mark the miss edge, not a second cache box.
- **Write + async side effects:** svc → db `INSERT`; svc → queue `publish
  x.created` (async); worker ← queue `consume` (async); worker → store.
- **Fan-out on write (feeds/chat):** svc → stream `publish`; fan-out worker
  → per-recipient inbox/cache; gateway ← push `deliver` (async).
- **Presigned upload:** client → api `POST /uploads` → `presigned PUT URL`;
  client → bucket `PUT object` (direct, solid); bucket → queue `ObjectCreated`
  (async) → worker (thumbnail/scan).
- **Outbox / CDC:** svc → db `INSERT row + outbox` (one txn); CDC → stream
  (async); consumers ← stream.
- **Auth at the edge:** client → gateway `Bearer JWT`; gateway → IdP/JWKS
  `verify` (cached); gateway → svc `X-User-Id`.
- **Rate limit:** gateway → cache `INCR rl:<key>  TTL 60s`; `429` edge back
  with `tone="err"`.
- **Realtime:** client ↔ ws gateway `WebSocket` (both directions = two edges
  or one labelled `WS (bi-dir)`); presence in cache with TTL heartbeat.

## 6. Conceptual vs traced

- **Traced** (a repo exists): every label comes from code you read; cite
  file:line in the reply; inferred hops get `?` and `tone="muted"`.
- **Conceptual** (design question, no repo): put `(conceptual)` in the title
  and use standard, specific labels from the recipes above. Don't `?` them.

## 7. Before you call it done

- Can a newcomer follow step 1 → N with a finger and say what each hop does?
- Is every store named by what it holds (`urls · Postgres`), not just "DB"?
- Is the one tradeoff the design hinges on visible (a note, a red edge)?
- Cut boxes with no labelled edge; cut monitoring/logging unless asked.
