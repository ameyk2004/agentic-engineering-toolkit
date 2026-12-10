"""CONCEPT MAP (no time order): caching strategies → what can go wrong → fixes.

A map is a System with numbered=False and kind="concept" (no icon): clusters
are zones, every edge is a short relationship ("risks", "avoids"), each node's
tech line is its one-line definition. Green = the problem a strategy avoids;
the hot spot (the concern most strategies share) is the one red node.

    python3 ../../scripts/viz.py map-caching-strategies.py   # build + lint + PNG (in cwd)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from system import System  # noqa: E402

s = System("Caching strategies — what each one risks, and the fixes", direction="right",
           level=2, numbered=False)
s.zone("read", "read strategies")
s.zone("write", "write strategies")
s.zone("risk", "what can go wrong")
s.zone("fix", "mitigations")


def concept(id, label, zone, what, tone=None):
    s.node(id, label, kind="concept", zone=zone, tech=what, tone=tone)


concept("aside", "cache-aside", "read", "app: GET → miss → DB → SET")
concept("rthru", "read-through", "read", "cache loads from DB on miss")
concept("wthru", "write-through", "write", "write cache + DB, sync")
concept("wback", "write-back", "write", "write cache, flush DB later")
concept("waround", "write-around", "write", "write DB, skip the cache")

concept("stale", "staleness", "risk", "cache ≠ DB until TTL")
concept("lat", "write latency", "risk", "two writes on the hot path")
concept("loss", "data loss on crash", "risk", "unflushed dirty keys")
concept("herd", "thundering herd", "risk", "hot key expires → N DB reads", tone="err")
concept("cold", "miss after write", "risk", "next read pays the DB trip")

concept("inval", "invalidate on write", "fix", "DEL key after DB commit")
concept("aof", "AOF + replica", "fix", "fsync 1 s, failover copy")
concept("coalesce", "request coalescing", "fix", "1 loader per key, rest wait")
concept("jitter", "jittered TTL", "fix", "TTL ± 10% random")
concept("swr", "stale-while-revalidate", "fix", "serve stale, refresh async")

s.edge("rthru", "herd", "risks")
s.edge("aside", ["stale", "herd"], "risks")   # fan-out: "risks" said once
s.edge("wthru", "stale", "avoids", tone="ok")
s.edge("wthru", "lat", "adds")
s.edge("wback", "lat", "avoids", tone="ok")
s.edge("wback", "loss", "risks")
s.edge("waround", "cold", "causes")
s.edge("herd", "coalesce", "N misses → 1 query")
s.edge("herd", "jitter", "spreads expiries")
s.edge("herd", "swr", "no blocking miss")
s.edge("stale", "inval", "shrinks window")
s.edge("loss", "aof", "bounds loss to ~1 s")

print("\n".join(s.check()) or "check: clean")
s.render().save(sys.argv[1] if len(sys.argv) > 1 else "map-caching-strategies.excalidraw")
