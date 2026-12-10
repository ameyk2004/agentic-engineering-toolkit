"""System-design example: a URL shortener, create path + redirect path.

Write the graph, not coordinates. With no direction, System lays it out in tier
columns (clients | edge | services | async | data), zones as bands, brand logos from
the tech line (Postgres, Redis, Kafka, ClickHouse), every arrow bound to its boxes
and every label bound to its arrow. Two stories share the boxes, so each gets its
own count: W1… for the write path, R1… for the redirect path.

    python3 system-url-shortener.py [--level N] [out.excalidraw]
    python3 ../../scripts/render.py system-url-shortener.excalidraw

One spec, every level: boxes marked level=2 (key-gen, replicas) drop out of the
HLD (--level 1: seven boxes, logos, short labels) and take their edges with them;
3 (default) adds them, tech lines and notes; 4 is the LLD (plus the analytics
consumer and store, and the request / row details under each arrow).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from system import System  # noqa: E402

args = sys.argv[1:]
level = 3
if "--level" in args:
    i = args.index("--level")
    level = int(args[i + 1])
    del args[i:i + 2]
title = {1: "URL shortener — HLD", 4: "URL shortener — LLD"}.get(level, "URL shortener — create & redirect")
s = System(title, level=level)

s.zone("edge", "Edge")
s.zone("vpc", "VPC · us-east-1")
s.zone("data", "Data tier", parent="vpc")
s.zone("analytics", "Click analytics (async)", parent="vpc")

# level=1 boxes are the HLD (≤7); level=2 adds the supporting cast; the analytics
# pipeline's insides only matter in the LLD (level=4)
s.node("users", "Clients", kind="users", tech="browser · mobile")
s.node("cdn", "CDN", kind="cdn", zone="edge", tech="CloudFront", note="caches 302s 60s")
s.node("lb", "Load balancer", kind="lb", zone="vpc", tech="ALB · L7", note="TLS · 429 rate limit")
s.node("api", "URL API", kind="service", zone="vpc", tech="Go · 6 pods", note="stateless")
s.node("kgs", "Key-gen", kind="service", zone="vpc", tech="Go", note="pre-allocated base62 ranges", level=2)
s.node("cache", "Cache", kind="cache", zone="data", tech="Redis", note="url:{code} TTL 24h")
s.node("db", "urls", kind="db", zone="data", tech="Postgres", note="PK short_code")
s.node("replica", "Read replicas", kind="db", zone="data", tech="Postgres ×3", level=2)
s.node("q", "click-events", kind="queue", zone="analytics", tech="Kafka")
s.node("consumer", "Click consumer", kind="worker", zone="analytics", tech="Go", level=4)
s.node("olap", "Click store", kind="db", zone="analytics", tech="ClickHouse", level=4)

# write path
s.edge("users", "lb", "POST /api/urls", step="W1", detail="{ long_url, alias? } -> 201 { short_url }")
s.edge("lb", "api", "route /api, /{code}", step="W2·R3")
s.edge("api", "kgs", "next code range", step="W2a")
s.edge("api", "db", "INSERT urls", tone="ok", step="W3", detail="(code, long_url, owner, expires_at)")
# redirect path
s.edge("users", "cdn", "GET /{code}", step="R1")
s.edge("cdn", "lb", "MISS → origin", step="R2")
s.edge("api", "cache", "GET url:{code}", step="R4", detail="hit -> 302 · TTL 24h")
s.edge("api", "replica", "SELECT on miss", step="R4a", detail="WHERE code = $1 · then SET url:{code}")
s.edge("api", "q", "publish click", async_=True, step="R5", detail="{ code, ts, ua, ref }")
# background
s.edge("db", "replica", "WAL stream", async_=True, step=False, tone="muted")
s.edge("q", "consumer", "consume", async_=True, step=False)
s.edge("consumer", "olap", "batch INSERT clicks", async_=True, step=False)

s.render().save(args[0] if args else "system-url-shortener.excalidraw")   # prints check: lines
