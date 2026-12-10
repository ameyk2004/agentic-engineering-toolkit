"""System-design example: a URL shortener, create path + redirect path.

Write the graph, not coordinates. With no direction, System lays it out in tier
columns (clients | edge | services | async | data), zones as bands, brand logos from
the tech line (Postgres, Redis, Kafka, ClickHouse), every arrow bound to its boxes
and every label bound to its arrow. Two stories share the boxes, so each gets its
own count: W1… for the write path, R1… for the redirect path.

    python3 system-url-shortener.py [out.excalidraw]
    python3 ../../scripts/render.py system-url-shortener.excalidraw
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from system import System  # noqa: E402

s = System("URL shortener — create & redirect", level=3)

s.zone("edge", "Edge")
s.zone("vpc", "VPC · us-east-1")
s.zone("data", "Data tier", parent="vpc")
s.zone("analytics", "Click analytics (async)", parent="vpc")

s.node("users", "Clients", kind="users", tech="browser · mobile")
s.node("cdn", "CDN", kind="cdn", zone="edge", tech="CloudFront", note="caches 302s 60s")
s.node("lb", "Load balancer", kind="lb", zone="vpc", tech="ALB · L7", note="TLS · 429 rate limit")
s.node("api", "URL API", kind="service", zone="vpc", tech="Go · 6 pods", note="stateless")
s.node("kgs", "Key-gen", kind="service", zone="vpc", tech="Go", note="pre-allocated base62 ranges")
s.node("cache", "Cache", kind="cache", zone="data", tech="Redis", note="url:{code} TTL 24h")
s.node("db", "urls primary", kind="db", zone="data", tech="Postgres", note="PK short_code")
s.node("replica", "Read replicas", kind="db", zone="data", tech="Postgres ×3")
s.node("q", "click-events", kind="queue", zone="analytics", tech="Kafka")
s.node("consumer", "Click consumer", kind="worker", zone="analytics", tech="Go")
s.node("olap", "Click store", kind="db", zone="analytics", tech="ClickHouse")

# write path
s.edge("users", "lb", "POST /api/urls", step="W1")
s.edge("lb", "api", "route /api, /{code}", step="W2·R3")
s.edge("api", "kgs", "next code range", step="W3")
s.edge("api", "db", "INSERT urls", tone="ok", step="W4")
# redirect path
s.edge("users", "cdn", "GET /{code}", step="R1")
s.edge("cdn", "lb", "MISS → origin", step="R2")
s.edge("api", "cache", "GET url:{code}", step="R4")
s.edge("api", "replica", "SELECT on miss", step="R5")
s.edge("api", "q", "publish click", async_=True, step="R6")
# background
s.edge("db", "replica", "WAL stream", async_=True, step=False, tone="muted")
s.edge("q", "consumer", "consume", async_=True, step=False)
s.edge("consumer", "olap", "batch INSERT clicks", async_=True, step=False)

problems = s.check()
print("\n".join(problems) or "check: clean")
s.render().save(sys.argv[1] if len(sys.argv) > 1 else "system-url-shortener.excalidraw")
