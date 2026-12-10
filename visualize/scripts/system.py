"""system.py — auto-laid-out system-design / architecture diagrams.

Write the graph, not coordinates. By default nodes go into tier columns (clients |
edge | gateway | services | async | data | external) with zones as bands — a compact
landscape board; at=(col, row) on every node gives a hand-composed flow (cards,
state words, screenshots, record notes, a return loop); direction="down"/"right"
uses ELK layered. Arrows are bound to their shapes (labels to the arrows in
architecture views), so the drawing stays intact when boxes move in Excalidraw.

    from system import System
    s = System("URL shortener — create & redirect", direction="right", level=3)
    s.zone("vpc", "VPC · us-east-1")
    s.zone("data", "Data tier", parent="vpc")            # zones nest
    s.node("users", "Users", kind="users")
    s.node("api", "URL API", kind="service", zone="vpc", tech="Go · 6 pods", note="stateless")
    s.node("db", "urls", kind="db", zone="data", tech="Postgres", note="PK short_code")
    s.edge("users", "api", "POST /urls")                  # numbered "1  POST /urls"
    s.edge("api", "db", "INSERT url", tone="ok")
    s.edge("api", "q", "publish click", async_=True)      # dashed
    print(s.check())                                      # [] when clean
    s.render().save("out.excalidraw")                     # or s.render(doc, x, y) -> Box

Level: 1 = labels only · 2 = + tech · 3 (default) = + notes · 4/5 = + edge detail.
direction: "right" (default) | "down" | "left" | "up" | "auto" (tries right and down,
keeps the one closer to a 16:10 page — long chains usually read better top-down).
elbowed=True emits Excalidraw elbow arrows (re-route themselves when boxes move).
Needs node + .renderer/elk.bundled.js (scripts/setup.sh) for the ELK layout; without
them a simple layered fallback is used so the DSL still works.
"""
from __future__ import annotations

from contextlib import contextmanager

import math
import re

from excal import (Box, Doc, GRID, HAND, INK, MONO, MUTED, SANS, SECTION, TONES, bind_arrow, group,
                   snap, text_size)

try:
    import icons  # agent-provided: KIND, draw(doc, ref, x, y, size) -> Box, exists(ref)
except ImportError:  # pragma: no cover - degrade to no icons
    icons = None

try:
    from layout import elk, have_elk
except ImportError:  # pragma: no cover
    elk = None

    def have_elk() -> bool:
        return False

# ------------------------------------------------------------------ style ----
LABEL_SIZE, TECH_SIZE, NOTE_SIZE = 20, 13, 14     # node label (hand), tech (mono), note (hand)
EDGE_SIZE, DETAIL_SIZE, ZONE_SIZE = 16, 13, 16    # edge label (hand), edge detail (mono), zone label
ICON = 40                                          # icon box inside a node
PAD_X, PAD_Y, ICON_GAP = 20, 16, 12
MIN_W, MIN_H = 160, 80
GAP = 6                                            # arrow end ↔ shape outline (binding gap)
LABEL_PAD_X, LABEL_PAD_Y = 14, 6                   # room ELK keeps around an edge label
MASK_PAD = 6                                       # extra width on bound labels: the arrow
                                                   # is masked this far either side of the text
CAP = 20                                           # cylinder cap height
SLOTS = 3 * 14                                     # queue slot strip width

CYLINDER = {"db", "database", "cache", "store", "storage", "bucket", "blob", "warehouse", "olap",
            "datastore", "table", "index", "search"}
QUEUE = {"queue", "topic", "stream", "bus", "pubsub", "log", "kafka", "events"}
SERVICE = {"service", "api", "worker", "consumer", "function", "lambda", "job", "server", "app"}
VAGUE = {"sends data", "send data", "data", "calls", "call", "uses", "use", "request", "requests",
         "response", "talks to", "connects", "connects to", "sends", "gets", "reads", "writes",
         "updates", "query", "queries", "message", "messages", "event", "events"}

DIRECTIONS = {"right": "RIGHT", "down": "DOWN", "left": "LEFT", "up": "UP"}

STATE_SIZE = 20      # state words
FLOW_ICON = 32       # brand logo on top of a flow box
REC_SIZE, REC_MONO = 15, 13   # record / step titles (hand) and their fields (mono)

# Tier columns: clients | edge | gateway | services | async | data | external
TIERS = {
    0: {"users", "user", "client", "browser", "mobile", "desktop", "laptop", "device", "iot", "person",
        "terminal", "card", "attacker", "spa", "initial"},
    1: {"dns", "cdn", "waf", "lb", "loadbalancer", "firewall", "proxy", "edge", "internet"},
    2: {"gateway", "api-gateway", "apigw", "ingress", "bff"},
    4: {"queue", "topic", "stream", "bus", "pubsub", "eventbus", "kafka", "events", "log"},
    5: {"db", "database", "cache", "store", "storage", "bucket", "blob", "search", "warehouse", "olap",
        "datastore", "table", "index", "objectstore", "sql", "nosql", "docdb", "graphdb", "datalake",
        "disk", "file", "archive"},
    6: {"external", "saas", "thirdparty", "3rdparty", "cloud", "vendor", "provider", "idp", "payment",
        "email", "sms", "push", "partner", "final"},
}
TIER_OF = {k: t for t, ks in TIERS.items() for k in ks}   # everything else: 3 (services)

# tech words that name a brand with a logo/library icon (checked with icons.exists)
BRANDS = {
    "postgres": "logo:postgresql", "postgresql": "logo:postgresql", "pg": "logo:postgresql",
    "redis": "logo:redis", "valkey": "logo:redis", "kafka": "logo:apachekafka",
    "cassandra": "logo:apachecassandra", "scylla": "logo:apachecassandra", "clickhouse": "logo:clickhouse",
    "s3": "aws:S3", "dynamodb": "logo:dynamodb", "elasticsearch": "logo:elasticsearch",
    "opensearch": "aws:OpenSearch Service", "rabbitmq": "logo:rabbitmq", "nginx": "logo:nginx",
    "mongodb": "logo:mongodb", "mongo": "logo:mongodb", "mysql": "logo:mysql", "mariadb": "logo:mariadb",
    "kubernetes": "logo:kubernetes", "k8s": "logo:kubernetes", "docker": "logo:docker",
    "stripe": "logo:stripe", "paypal": "logo:paypal", "graphql": "logo:graphql",
    "spark": "logo:apachespark", "airflow": "logo:apacheairflow", "flink": "logo:apacheflink",
    "pulsar": "logo:apachepulsar", "nats": "logo:natsdotio", "envoy": "logo:envoyproxy",
    "cloudflare": "logo:cloudflare", "fastly": "logo:fastly", "akamai": "logo:akamai",
    "cloudfront": "aws:CloudFront", "alb": "aws:ALB", "elb": "aws:ELB", "sqs": "aws:SQS", "sns": "aws:SNS",
    "lambda": "aws:Lambda", "kinesis": "aws:Kinesis", "bigquery": "logo:googlebigquery",
    "pubsub": "logo:googlepubsub", "firebase": "logo:firebase", "fcm": "logo:firebase",
    "cockroachdb": "logo:cockroachlabs", "neo4j": "logo:neo4j", "influxdb": "logo:influxdb",
    "minio": "logo:minio", "keycloak": "logo:keycloak", "okta": "logo:okta", "auth0": "logo:auth0",
    "kong": "logo:kong", "istio": "logo:istio", "consul": "logo:consul", "prometheus": "logo:prometheus",
    "grafana": "logo:grafana", "snowflake": "logo:snowflake", "databricks": "logo:databricks",
    "supabase": "logo:supabase", "memcached": "sd:Cache (key-value)", "ios": "logo:apple",
    "android": "logo:android", "chrome": "logo:googlechrome", "safari": "logo:safari",
    "firefox": "logo:firefox", "iceberg": "data:Iceberg", "trino": "data:Trino",
    "superset": "data:Superset", "presto": "data:Trino",
}
NO_KIND_ICON = {"service", "step", "app", "final", "initial"}   # a generic box says nothing an icon would add
# languages: informative on service / worker / function boxes when they lead the tech line
LANGS = {"go": "logo:go", "golang": "logo:go", "python": "logo:python", "py": "logo:python",
         "java": "logo:openjdk", "jvm": "logo:openjdk", "kotlin": "logo:openjdk",
         "node": "logo:nodedotjs", "node.js": "logo:nodedotjs", "nodejs": "logo:nodedotjs",
         "c#": "logo:dotnet", "csharp": "logo:dotnet", ".net": "logo:dotnet", "dotnet": "logo:dotnet",
         "rust": "logo:rust", "typescript": "logo:typescript", "ts": "logo:typescript",
         "javascript": "logo:javascript", "js": "logo:javascript", "deno": "logo:typescript"}
NOT_BRANDS = {"go", "golang", "python", "java", "javascript", "typescript", "node", "nodejs", "node.js",
              "rust", "ruby", "php", "kotlin", "scala", "swift", "elixir", "c", "c++", "c#", "dotnet",
              ".net", "react", "vue", "angular", "svelte", "express", "django", "flask", "fastapi",
              "spring", "rails", "next.js", "nextjs", "grpc", "http", "http/2", "https", "rest", "app",
              "api", "sdk", "ui", "web"}

_AUTO = object()   # "use the kind's default icon"


def _image_size(path) -> tuple[int, int]:
    """(width, height) of a png / jpeg / svg without third-party libraries."""
    import struct
    try:
        data = open(path, "rb").read()
    except OSError:
        return (0, 0)
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            marker, ln = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return (w, h)
            i += 2 + ln
    m = re.search(rb'viewBox="[\d.\s-]+?\s([\d.]+)\s([\d.]+)"', data[:2000])
    if m:
        return (int(float(m.group(1))), int(float(m.group(2))))
    return (0, 0)


def _seg_hits(p, q, r) -> bool:
    """Does the axis-aligned (or any) segment p→q touch rect r=(x0, y0, x1, y1)?"""
    for i in range(21):
        t = i / 20
        x, y = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
            return True
    if abs(p[0] - q[0]) < 0.5 and r[0] <= p[0] <= r[2]:      # vertical, exact test
        return min(p[1], q[1]) <= r[3] and max(p[1], q[1]) >= r[1]
    if abs(p[1] - q[1]) < 0.5 and r[1] <= p[1] <= r[3]:      # horizontal
        return min(p[0], q[0]) <= r[2] and max(p[0], q[0]) >= r[0]
    return False


def _near(p, q, d: float = 40) -> bool:
    return abs(p[0] - q[0]) <= d and abs(p[1] - q[1]) <= d


SIDES = ("auto", "above", "below", "left", "right")
_SIDE_ALIAS = {"top": "above", "bottom": "below", "under": "below", "over": "above"}
VIAS = ("top", "bottom", "left", "right")


def _side(side: str) -> str:
    """Normalise a note/record/steps side (top → above, bottom → below)."""
    s_ = _SIDE_ALIAS.get(str(side).lower(), str(side).lower())
    if s_ not in SIDES:
        raise ValueError(f"side={side!r}: use one of {', '.join(SIDES)} (top/bottom also work)")
    return s_


def _overlap(a: Box, b: Box, pad: float = 0) -> bool:
    return not (a.right + pad <= b.x or b.right + pad <= a.x or a.bottom + pad <= b.y or b.bottom + pad <= a.y)


def _wrap(text: str, size: float, font: int, max_w: float) -> str:
    """Greedy word wrap of each line to max_w px (keeps explicit newlines)."""
    out = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            cand = word if not line else line + " " + word
            if line and text_size(cand, size, font)[0] > max_w:
                out.append(line)
                line = word
            else:
                line = cand
        out.append(line)
    return "\n".join(out)


class System:
    """An architecture diagram as a graph: zones (nestable boundaries), nodes
    (components with a kind → icon/shape), edges (labelled interactions).

    Three layouts, picked automatically (layout="auto"):
      grid    — any node has at=(col, row): a hand-composed "architectural flow"
                (cards, state words, screenshots, record notes, return loops)
      tiers   — the default for architecture: columns by tier (clients | edge |
                gateway | services | async | data | external), zones as bands
      layered — ELK layered, when a direction is given ("down" for pipelines)
    """

    def __init__(self, title: str | None = None, direction: str | None = None, level: int = 3,
                 numbered: bool | None = None, label_wrap: float = 200, spacing: float = 1.0,
                 elbowed: bool = False, elk_options: dict | None = None, layout: str = "auto",
                 style: str = "plain", labels: str | None = None):
        if direction is not None and direction not in DIRECTIONS and direction != "auto":
            raise ValueError(f"direction must be one of {sorted(DIRECTIONS)} or 'auto'")
        if layout not in ("auto", "grid", "tiers", "layered"):
            raise ValueError("layout must be auto | grid | tiers | layered")
        self.title, self.direction, self.level = title, direction, int(level)
        self._dir = direction if direction in DIRECTIONS else "right"   # direction actually laid out
        self.numbered, self.label_wrap, self.spacing = numbered, label_wrap, spacing
        self.elk_options = dict(elk_options or {})   # raw ELK overrides for the root graph
        self.elbowed = elbowed   # Excalidraw elbow arrows: re-route themselves when boxes move
        self.layout_mode, self.style, self.labels = layout, style, labels
        self.zones: dict[str, dict] = {}
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []
        self.anns: list[dict] = []        # records / steps / notes attached to nodes
        self.outcomes: list[dict] = []
        self._declared: list[str] = []
        self.engine = None        # "grid" | "tiers" | "elk" | "fallback", set by layout()

    # ---------------------------------------------------------------- model ----
    def zone(self, id: str, label: str, parent: str | None = None, tone: str = "muted",
             level: int = 1) -> "System":
        """Dashed boundary region (VPC, region, trust zone). parent= nests it.
        level= is the lowest detail level it appears at (it also vanishes when
        none of its members is shown)."""
        self._declared.append(id)
        self.zones[id] = {"id": id, "label": label, "parent": parent, "tone": tone, "lvl": int(level)}
        return self

    def _add(self, id, label, kind, zone=None, at=None, tone=None, level=1, **extra) -> "System":
        self._declared.append(id)
        n = {"id": id, "label": label, "kind": kind, "zone": zone, "tech": None, "note": None,
             "icon": None, "tone": tone, "at": tuple(at) if at is not None else None, "tier": None,
             "badge": None, "w": None, "h": None, "lvl": int(level)}
        n.update(extra)
        self.nodes[id] = n
        return self

    def node(self, id: str, label: str, kind: str = "service", zone: str | None = None,
             tech: str | None = None, note: str | None = None, icon=_AUTO,
             tone: str | None = None, at: tuple | None = None, tier: int | None = None,
             badge: tuple | None = None, w: float | None = None, h: float | None = None,
             level: int = 1) -> "System":
        """A component. kind picks the shape (db/cache/bucket → cylinder, queue/topic
        → slotted box, else rounded box) and the tier column. Icon precedence:
        icon= ("aws:S3", "logo:stripe"; None = none) > a brand named in tech
        (Postgres, Kafka, S3 …) > the kind's icon (boxes only — cylinders and queues
        already say what they are). tech = mono line under the label (L≥2); note =
        small muted text beside it (L≥3); at=(col, row) places it on the grid;
        tier= overrides the tier column; badge=("Paid", "ok") draws a small
        status pill inside the box. level= is the lowest detail level the box
        appears at (System(level=1) is the HLD); hidden boxes take their edges."""
        return self._add(id, label, (kind or "service").lower(), zone, at, tone, level, tech=tech, note=note,
                         icon=icon, tier=tier, badge=badge, w=w, h=h)

    def card(self, id: str, header: str, at: tuple | None = None, logo: str | None = None,
             button: str | None = None, caption: str | None = None, body: str | None = None,
             tone: str = "blue", zone: str | None = None, w: float | None = None,
             h: float | None = None, level: int = 1) -> "System":
        """Environment card — the browser / device / app a flow starts from: thin
        colored outline, sans header with a small logo ("Mac · Chrome   Shop SPA"),
        dashed divider, an inner button box, monospace body, a caption."""
        return self._add(id, header, "card", zone, at, tone, level, icon=logo, button=button,
                         caption=caption, body=body, w=w, h=h)

    def state(self, id: str, text: str, tone: str = "ok", at: tuple | None = None,
              zone: str | None = None, level: int = 1) -> "System":
        """Colored state words instead of a decision diamond ("Cart EMPTY" red,
        "Cart VALID" green). Arrows can leave from / arrive at them."""
        return self._add(id, text, "state", zone, at, tone, level)

    def initial(self, id: str, at: tuple | None = None, zone: str | None = None, level: int = 1) -> "System":
        """State-machine start: a filled dot."""
        return self._add(id, "", "initial", zone, at, None, level)

    def final(self, id: str, label: str | None = None, at: tuple | None = None, tone: str | None = None,
              zone: str | None = None, level: int = 1) -> "System":
        """State-machine end: a bullseye, or — with a label — a state box with a
        double border (a terminal state such as CANCELLED)."""
        return self._add(id, label or "", "final", zone, at, tone, level)

    def image(self, id: str, path: str, at: tuple | None = None, w: float = 480,
              caption: str | None = None, zone: str | None = None, level: int = 1) -> "System":
        """An embedded screenshot (png/jpg/svg) with its URL caption above it."""
        return self._add(id, caption or "", "image", zone, at, None, level, path=str(path), w=w)

    def record(self, target: str, title: str, fields: str | None = None, side: str = "auto",
               tone: str | None = None) -> "System":
        """Record note beside a node for a write: title in hand font
        ("WRITE orders"), fields in mono ("order_id · cart_id\nstatus = PENDING")."""
        self.anns.append({"kind": "record", "target": target, "title": title, "fields": fields,
                          "side": _side(side), "tone": tone})
        return self

    def steps(self, target: str, items: list, side: str = "auto", start: int = 1) -> "System":
        """Numbered, ordered steps beside a node. Each item is "text", (text,
        mono_detail) or (text, mono_detail, tone)."""
        norm = []
        for it in items:
            it = (it,) if isinstance(it, str) else tuple(it)
            norm.append((it[0], it[1] if len(it) > 1 else None, it[2] if len(it) > 2 else None))
        self.anns.append({"kind": "steps", "target": target, "items": norm, "side": _side(side), "start": start})
        return self

    def note(self, target: str, text: str, side: str = "auto", tone: str = "muted",
             mono: bool = False) -> "System":
        """Small side note beside a node (muted by default; mono=True for values)."""
        self.anns.append({"kind": "note", "target": target, "text": text, "side": _side(side), "tone": tone,
                          "mono": mono})
        return self

    def outcome(self, text: str, tone: str = "ok", near: str | None = None,
                detail: str | None = None) -> "System":
        """The line the flow ends on ("order PAID — receipt emailed"), under the
        return loop (or under `near`), with an optional muted consequence line."""
        self.outcomes.append({"text": text, "tone": tone, "near": near, "detail": detail})
        return self

    def edge(self, src: str, dst: str, label: str | None = None, async_: bool = False,
             tone: str | None = None, step=None, detail: str | None = None,
             via: str | None = None, level: int = 1, _fan=None) -> "System":
        """A labelled interaction src → dst (either may be a list: one edge per pair,
        an identical label is drawn once; either may be a zone id). Two edges between
        the same pair become one arrow with stacked labels. async_=True draws it dashed. step= sets
        the number explicitly ("R1", 4) or False for none; otherwise edges are
        numbered in insertion order when the System is numbered. detail = muted mono
        line under the label (flows L≥3, architecture L≥4). via="bottom"|"top"|"left"|"right" (grid/tier
        layouts) routes it through a channel outside everything — the return loop."""
        if via is not None and via not in VIAS:
            raise ValueError(f"via={via!r}: use one of {', '.join(VIAS)} (or None)")
        if isinstance(src, (list, tuple)) or isinstance(dst, (list, tuple)):   # fan-out / fan-in
            fan = object()   # one call = one label, one step number
            for a in (src if isinstance(src, (list, tuple)) else [src]):
                for b in (dst if isinstance(dst, (list, tuple)) else [dst]):
                    self.edge(a, b, label, async_, tone, step, detail, via, level, _fan=fan)
            return self
        self.edges.append({"src": src, "dst": dst, "label": label, "async": async_, "tone": tone,
                           "lvl": int(level), "fan": _fan,
                           "step": step, "detail": detail, "via": via, "i": len(self.edges)})
        return self

    # ---------------------------------------------------------------- check ----
    def check(self) -> list[str]:
        """Model lint: ERROR lines must be fixed, WARN lines are judgment calls.
        Errors come from the whole model; warnings from what this level shows."""
        errs = [p_ for p_ in self._check_body() if p_.startswith("ERROR")]
        with self._view():
            warns = [p_ for p_ in self._check_body() if not p_.startswith("ERROR")]
            shown = [n for n in self.nodes.values() if n["kind"] not in ("state", "image", "initial", "final")]
        if self.level <= 1 and len(shown) > 7:
            warns.append(f"WARN: HLD should be ≤7 boxes ({len(shown)} shown) — mark details level=2")
        out = []
        for p_ in errs + warns:
            if p_ not in out:
                out.append(p_)
        return out

    @contextmanager
    def _view(self):
        """Swap in what self.level shows: nodes/edges/zones marked level ≤ it, zones
        that still hold a member, edges whose ends are both shown (renumbered)."""
        if getattr(self, "_in_view", False):
            yield
            return
        full = (self.nodes, self.edges, self.zones, self.anns, self.outcomes)
        L = self.level
        nodes = {k: n for k, n in self.nodes.items() if n.get("lvl", 1) <= L}
        keep = set()
        for n in nodes.values():
            keep.update(z for z in self._zone_chain(n["zone"] or "") if self.zones[z].get("lvl", 1) <= L)
        zones = {}
        for z in self.zones:
            if z in keep:
                par = self.zones[z]["parent"]
                chain = [c for c in self._zone_chain(par or "") if c in keep]
                zones[z] = {**self.zones[z], "parent": chain[-1] if chain else None}
        vis = {}
        for k, n in nodes.items():
            chain = [c for c in self._zone_chain(n["zone"] or "") if c in zones]
            vis[k] = {**n, "zone": chain[-1] if chain else (n["zone"] if n["zone"] not in self.zones else None)}
        ends = set(vis) | set(zones)
        edges = []
        for e in self.edges:
            if e.get("lvl", 1) <= L and e["src"] in ends and e["dst"] in ends:
                edges.append({**e, "i": len(edges)})
        anns = [a for a in self.anns if a["target"] in vis]
        outs = [o if not o["near"] or o["near"] in vis else {**o, "near": None} for o in self.outcomes]
        self.nodes, self.edges, self.zones, self.anns, self.outcomes = vis, edges, zones, anns, outs
        self._in_view = True
        try:
            yield
        finally:
            self.nodes, self.edges, self.zones, self.anns, self.outcomes = full
            self._in_view = False

    def _check_body(self) -> list[str]:
        out = []
        seen = set()
        for i in self._declared:
            if i in seen:
                out.append(f"ERROR: duplicate id {i!r}")
            seen.add(i)
        for z in self.zones.values():
            if z["parent"] and z["parent"] not in self.zones:
                out.append(f"ERROR: zone {z['id']!r}: unknown parent zone {z['parent']!r}")
            elif z["parent"] and z["id"] in self._zone_chain(z["parent"]):
                out.append(f"ERROR: zone {z['id']!r}: parent chain loops back to itself")
        for n in self.nodes.values():
            if n["zone"] and n["zone"] not in self.zones:
                out.append(f"ERROR: node {n['id']!r}: unknown zone {n['zone']!r}")
        indeg = {k: 0 for k in self.nodes}
        touched = set()
        for e in self.edges:
            name = f"edge {e['src']}→{e['dst']}"
            for end in (e["src"], e["dst"]):
                if end not in self.nodes and end not in self.zones:
                    out.append(f"ERROR: {name}: unknown node {end!r}")
            if e["dst"] in indeg:
                indeg[e["dst"]] += 1
            touched.update((e["src"], e["dst"]))
            for end in (e["src"], e["dst"]):   # an edge to a zone reaches its members
                if end in self.zones:
                    touched.update(k for k, n in self.nodes.items() if end in self._zone_chain(n["zone"] or ""))
            lab = (e["label"] or "").strip()
            if not lab:
                if e["step"] is not None and e["step"] is not False:
                    out.append(f"WARN: {name}: numbered but unlabeled — say what travels")
                elif self.nodes.get(e["dst"], {}).get("kind") not in ("final",) and \
                        self.nodes.get(e["src"], {}).get("kind") not in ("initial",):
                    out.append(f"WARN: {name}: no label — fine for a structural link, otherwise say "
                               f"what travels (POST /x, INSERT t, publish e)")
                continue
            if re.sub(r"\s+", " ", lab.lower()).strip(" .") in VAGUE:
                out.append(f"WARN: {name}: vague label {lab!r} — name the real call/query/event")
            if len(lab) > (60 if self._mode() == "grid" else 40):
                out.append(f"WARN: {name}: label is {len(lab)} chars — keep ≤40, move detail to detail= or a note")
        boxes = [n for n in self.nodes.values() if n["kind"] not in ("state", "image", "initial", "final")]
        if self.level <= 3 and len(boxes) > 15:
            out.append(f"WARN: {len(boxes)} nodes at L{self.level} — split by C4 level/phase (≤15 per diagram)")
        for k, d in indeg.items():
            if d >= 5:
                out.append(f"WARN: node {k!r} has {d} incoming edges — hub; consider splitting the view")
        for k in self.nodes:
            if k not in touched:
                out.append(f"WARN: node {k!r} is isolated — connect it or cut it")
        if self.level >= 3 and self._mode() != "grid":   # flow boxes are named by what they do
            for n in self.nodes.values():
                if not n["tech"] and (n["kind"] in SERVICE | CYLINDER | QUEUE):
                    out.append(f"WARN: node {n['id']!r} ({n['kind']}) has no tech= at L{self.level}")
        used = {n["zone"] for n in self.nodes.values()} | {z["parent"] for z in self.zones.values()}
        for z in self.zones:
            if z not in used:
                out.append(f"WARN: zone {z!r} is empty")
        for a in self.anns:
            if a["target"] not in self.nodes:
                out.append(f"ERROR: {a['kind']} on unknown node {a['target']!r}")
        for o in self.outcomes:
            if o["near"] and o["near"] not in self.nodes:
                out.append(f"ERROR: outcome near unknown node {o['near']!r}")
        placed = [n for n in self.nodes.values() if n["at"] is not None]
        if placed and len(placed) != len(self.nodes):
            miss = [n["id"] for n in self.nodes.values() if n["at"] is None]
            out.append(f"ERROR: grid layout: every node needs at=(col, row) — missing on {miss}")
        cells = {}
        for n in placed:
            if n["at"] in cells:
                out.append(f"ERROR: {n['id']!r} and {cells[n['at']]!r} share cell {n['at']}")
            cells[n["at"]] = n["id"]
        if placed and len(placed) == len(self.nodes):   # a grid zone is the bbox of its members
            for z in self.zones:
                ms = [n["at"] for n in placed if z in self._zone_chain(n["zone"] or "")]
                if not ms:
                    continue
                c0, c1 = min(c for c, _ in ms), max(c for c, _ in ms)
                r0, r1 = min(r for _, r in ms), max(r for _, r in ms)
                inside = [n["id"] for n in placed if c0 <= n["at"][0] <= c1 and r0 <= n["at"][1] <= r1
                          and z not in self._zone_chain(n["zone"] or "")]
                if inside:
                    out.append(f"WARN: zone {z!r} spans cells ({c0},{r0})–({c1},{r1}) and would swallow "
                               f"{inside} — move them out or put them in the zone")
        if self._mode() == "layered" and (self.anns or self.outcomes):
            out.append("WARN: records / steps / notes / outcomes are drawn by the grid and tier layouts only")
        out += self._check_numbering()
        if self._mode() == "grid" and self.numbered is None:
            explicit = [e for e in self.edges if e["step"] not in (None, False)]
            silent = [e for e in self.edges if e["step"] is None and e["label"]]
            if explicit and silent:
                out.append(f"WARN: grid flows number only explicit step= — {len(silent)} labelled edges stay "
                           f"unnumbered; pass numbered=True to count them all, or step=False to say so")
        return out

    def _check_numbering(self) -> list[str]:
        """Two stories under one count read as one ordered path. Flag an auto-numbered
        edge that jumps back to an entry point after the count has moved on."""
        if not self._numbered():
            return []
        auto = [e for e in self.edges if e["step"] is None and e["src"] in self.nodes
                and self.nodes[e["src"]]["kind"] != "initial"]
        has_in = {e["dst"] for e in self.edges}
        nums = {id(e): n for e, n in zip(self.edges, self._numbers())}
        for prev, e in zip(auto, auto[1:]):
            if e["src"] not in has_in and prev["src"] != e["src"]:
                return [f"WARN: numbering restarts at {e['src']}→{e['dst']} (step {nums[id(e)]}) after the "
                        f"count moved on — two stories under one count; number them apart with "
                        f"step=\"W1\"… / step=\"R1\"…"]
        return []

    # ------------------------------------------------------------- measuring ----
    def _shown(self, n: dict) -> tuple[str | None, str | None]:
        tech = n["tech"] if self.level >= 2 else None
        note = n["note"] if self.level >= 3 else None
        return tech, note

    @staticmethod
    def _brand(tech: str | None, kind: str = "service", langs: bool = True):
        """The logo for the node's PRIMARY tech — the first "·" part of tech
        ("Postgres ×3" → logo:postgresql, "Kafka · key=id" → Kafka). Whole words
        only; a language counts only on service-like boxes ("Go · gRPC" on a
        service → the Go logo), never on clients or stores."""
        if not tech or icons is None:
            return None
        head = re.split(r"\s*[·|,;]\s*|\s+-\s+", tech.strip(), maxsplit=1)[0].lower()
        toks = [t for t in re.split(r"[\s/()×+]+", head) if t]
        cands = ([" ".join(toks)] if len(toks) > 1 else []) + toks[:1]
        for t in cands:
            t = t.strip(".:-")
            if not t or len(t) < 2:
                continue
            ref = BRANDS.get(t)
            if ref is None and t in LANGS:
                ref = LANGS[t] if kind in SERVICE and langs else None
            elif ref is None and t not in NOT_BRANDS and len(t) >= 4:
                try:
                    hits = icons.find(t, limit=4)
                except Exception:
                    hits = []
                key = re.sub(r"[^a-z0-9]", "", t)
                for h in hits:   # whole-name match only: "trino" → data:Trino, never a near miss
                    name = re.sub(r"[^a-z0-9]", "", h.split(":", 1)[1].lower())
                    if name == key or (h.startswith("logo:") and name in (key, "apache" + key)):
                        ref = h
                        break
            try:
                if ref and icons.exists(ref):
                    return ref
            except Exception:
                pass
        return None

    def _langs_distinguish(self) -> bool:
        """Language logos only help while they tell boxes apart: three or more boxes
        with the same one (six Go services) and the board drops them all."""
        key = (id(self.nodes), len(self.nodes))
        cache = getattr(self, "_lang_cache", None)
        if cache and cache[0] == key:
            return cache[1]
        count = {}
        for n in self.nodes.values():
            if n["icon"] is _AUTO and n["kind"] in SERVICE:
                ref = self._brand(n["tech"], n["kind"])
                if ref in LANGS.values():
                    count[ref] = count.get(ref, 0) + 1
        ok = not any(c >= 3 for c in count.values())
        self._lang_cache = (key, ok)
        return ok

    def _icon_ref(self, n: dict, shape: str = "box"):
        """Explicit icon= > the brand of the primary tech > the kind's icon (boxes
        only; a plain service gets none — the gear on every box is noise)."""
        if icons is None or n["icon"] is None:
            return None
        ref = n["icon"]
        if ref is _AUTO:
            ref = self._brand(n["tech"], n["kind"], langs=self._langs_distinguish())
            if ref is None and shape == "box" and n["kind"] not in NO_KIND_ICON:
                ref = getattr(icons, "KIND", {}).get(n["kind"])
                if ref and ref.endswith("+label"):   # the node has its own label
                    ref = ref[: -len("+label")]
        if not ref:
            return None
        try:
            return ref if icons.exists(ref) else None
        except Exception:
            return None

    def _measure_node(self, n: dict) -> dict:
        k = n["kind"]
        if k == "card":
            return self._measure_card(n)
        if k == "state":
            tw, th = text_size(n["label"], STATE_SIZE, HAND)
            return {"w": math.ceil(tw + 16), "h": math.ceil(th + 12), "shape": "state", "tw": tw, "th": th,
                    "note": None, "tech": None, "icon": None}
        if k == "initial":
            return {"w": 26, "h": 26, "shape": "initial", "note": None, "tech": None, "icon": None}
        if k == "final" and not n["label"]:
            return {"w": 32, "h": 32, "shape": "final", "note": None, "tech": None, "icon": None}
        if k == "image":
            iw, ih = _image_size(n["path"])
            w = n["w"] or 480
            h = round(w * ih / iw) if iw else round(w * 0.5)
            return {"w": w, "h": h, "shape": "image", "note": None, "tech": None, "icon": None}
        tech, note = self._shown(n)
        shape = "cylinder" if k in CYLINDER else "queue" if k in QUEUE else "box"
        ref = self._icon_ref(n, shape)
        lw, lh = text_size(n["label"], LABEL_SIZE, HAND)
        tw, th = text_size(tech, TECH_SIZE, MONO) if tech else (0, 0)
        text_w, text_h = max(lw, tw), lh + (th + 4 if tech else 0)
        badge = n.get("badge")
        bw, bh = (text_size(badge[0], 18, HAND)[0] + 40, 40) if badge else (0, 0)
        flow = self._mode() == "grid" and shape == "box"
        if flow:   # composed flows: label centered, brand logo on top, status pill below
            content_w = max(text_w, bw)
            content_h = (FLOW_ICON + 10 if ref else 0) + text_h + (bh + 14 if badge else 0)
            w = max(200, math.ceil((content_w + 80) / GRID) * GRID)
            h = max(MIN_H, math.ceil((content_h + 2 * 22) / GRID) * GRID)
        else:
            content_w = text_w + (ICON + ICON_GAP if ref else 0)
            content_h = max(text_h, ICON if ref else 0) + (bh + 10 if badge else 0)
            extra_w = SLOTS if shape == "queue" else 0
            extra_h = 2 * CAP if shape == "cylinder" else 0
            w = max(MIN_W, math.ceil((max(content_w, bw) + 2 * PAD_X + extra_w) / GRID) * GRID)
            h = max(MIN_H + (CAP if shape == "cylinder" else 0),
                    math.ceil((content_h + 2 * PAD_Y + extra_h) / GRID) * GRID)
        w, h = max(w, n.get("w") or 0), max(h, n.get("h") or 0)
        m = {"w": w, "h": h, "shape": shape, "icon": ref, "tech": tech, "note": note, "flow": flow,
             "lw": lw, "lh": lh, "tw": tw, "th": th, "text_w": text_w, "text_h": text_h,
             "content_w": content_w, "content_h": content_h, "badge": badge, "bw": bw, "bh": bh}
        if note:
            m["note_wh"] = text_size(note, NOTE_SIZE, HAND)
        return m

    def _measure_card(self, n: dict) -> dict:
        hw, _ = text_size(n["label"], 16, SANS)
        bw = text_size(n["button"], 16, HAND)[0] + 48 if n.get("button") else 0
        bodw, bodh = text_size(n["body"], 12, MONO) if n.get("body") else (0, 0)
        cw, ch = text_size(n["caption"], 16, HAND) if n.get("caption") else (0, 0)
        w = max(300, math.ceil((max(hw + 70, bw + 80, bodw + 40, cw + 60)) / GRID) * GRID)
        h = 44 + 30 + (50 + 40 if bw else 0) + (bodh + 24 if bodh else 0) + (ch + 30 if ch else 0) + 10
        w, h = max(w, n.get("w") or 0), max(math.ceil(max(h, 200) / GRID) * GRID, n.get("h") or 0)
        return {"w": w, "h": h, "shape": "card", "note": None, "tech": None, "icon": n["icon"],
                "bw": bw, "bodh": bodh, "ch": ch}

    def _label_texts(self, wrap: float, det_level: int) -> list:
        """Per edge: None when it is folded into another arrow, else {"text", "detail"}.
        Parallel edges (same pair, same style) become one arrow with stacked lines;
        an identical label on a fan-out / fan-in is said once; a step number is
        glued to its first word with non-breaking spaces so wrapping never splits it."""
        nums = self._numbers()
        prim, first, hidden = {}, {}, set()
        for e in self.edges:
            key = (e["src"], e["dst"], e["async"], e["tone"], e.get("via"))
            if e["src"] != e["dst"] and key in first:
                prim[e["i"]] = first[key]
                hidden.add(e["i"])
            else:
                first[key] = prim[e["i"]] = e["i"]
        self._hidden = hidden
        acc = {}
        for e, num in zip(self.edges, nums):
            lab = (e["label"] or "").strip()
            lab = _wrap(lab, EDGE_SIZE, HAND, wrap) if lab else ""
            if num and lab:
                head, *rest = lab.split("\n")
                txt = "\n".join([f"{num}\u00a0\u00a0{head}"] + rest)
            else:
                txt = num or lab
            det = e["detail"] if self.level >= det_level and e["detail"] else None
            t, d = acc.setdefault(prim[e["i"]], ([], []))
            if txt:
                t.append(txt)
            if det:
                d.append(det)
        out, said = [], set()
        for e in self.edges:
            if e["i"] in hidden:
                out.append(None)
                continue
            t, d = acc.get(e["i"], ([], []))
            txt, det = "\n".join(t), "\n".join(d) or None
            f = e.get("fan")   # only a single fan-out call draws its label once
            if txt and f is not None:
                if id(f) in said:
                    txt, det = "", None
                said.add(id(f))
            out.append({"text": txt, "detail": det})
        return out

    def _edge_text(self, e: dict, number: str | None) -> str:
        lab = (e["label"] or "").strip()
        lab = _wrap(lab, EDGE_SIZE, HAND, self.label_wrap) if lab else ""
        if number and lab:
            lab = f"{number}  {lab}"
            first, *rest = lab.split("\n")
            if text_size(first, EDGE_SIZE, HAND)[0] > self.label_wrap + 40 and " " in first:
                lab = _wrap(lab, EDGE_SIZE, HAND, self.label_wrap + 40)
        elif number:
            lab = number
        return lab

    def _numbered(self) -> bool:
        """numbered=None means: number architecture views, not composed flows
        (flows number only the steps given explicitly)."""
        return self.numbered if self.numbered is not None else self._mode() != "grid"

    def _numbers(self) -> list[str | None]:
        out, k = [], 0
        numbered = self._numbered()
        fan_no = {}   # one fan-out call shares one number
        for e in self.edges:
            if e["step"] is False or (e["step"] is None and self.nodes.get(e["src"], {}).get("kind") == "initial"):
                out.append(None)
            elif e["step"] is not None:
                out.append(str(e["step"]))
            elif numbered:
                f = e.get("fan")
                if f is not None and f in fan_no:
                    out.append(fan_no[f])
                    continue
                k += 1
                out.append(str(k))
                if f is not None:
                    fan_no[f] = str(k)
            else:
                out.append(None)
        return out

    # ---------------------------------------------------------------- layout ----
    def _zone_chain(self, zid):
        chain = []
        while zid and zid in self.zones and zid not in chain:
            chain.append(zid)
            zid = self.zones[zid]["parent"]
        return chain[::-1]   # outermost first

    def elk_graph(self, sizes: dict, labels: list[dict], wrap: bool = False) -> dict:
        """The ELK JSON graph (exposed for experimenting with options)."""
        sp = self.spacing
        horiz = self._dir in ("right", "left")
        # Spacing is read from each node's PARENT graph in ELK (not inherited), so the
        # same spacing block goes on the root and on every zone.
        spacing = {
            "elk.spacing.nodeNode": round((60 if horiz else 70) * sp),
            "elk.layered.spacing.nodeNodeBetweenLayers": round((50 if horiz else 60) * sp),
            "elk.spacing.edgeNode": round(30 * sp),
            "elk.spacing.edgeEdge": round(24 * sp),
            "elk.layered.spacing.edgeNodeBetweenLayers": round(30 * sp),
            "elk.layered.spacing.edgeEdgeBetweenLayers": round(24 * sp),
            "elk.spacing.edgeLabel": 6,
            "elk.spacing.labelNode": 8,
            "elk.spacing.componentComponent": round(80 * sp),
        }
        spacing.update({k: v for k, v in self.elk_options.items() if "spacing" in k})
        spacing = {k: str(v) for k, v in spacing.items()}
        root = {
            "id": "__root",
            "layoutOptions": {
                "elk.algorithm": "layered",
                "elk.direction": DIRECTIONS[self._dir],
                "elk.edgeRouting": "ORTHOGONAL",
                "elk.hierarchyHandling": "INCLUDE_CHILDREN",
                "elk.layered.considerModelOrder.strategy": "NODES_AND_EDGES",
                "elk.layered.cycleBreaking.strategy": "DFS_NODE_ORDER",
                "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",
                "elk.layered.thoroughness": "30",
                "elk.layered.unnecessaryBendpoints": "false",
                "elk.json.edgeCoords": "ROOT",
                "elk.padding": "[top=0,left=0,bottom=0,right=0]",
                **spacing,
            },
            "children": [],
            "edges": [],
        }
        if wrap:   # fold a long strip into rows; ELK only wraps label-free graphs, so the
            # labels get their room from the layer spacing and sit mid-segment later
            room = max([(lab["box"][0] if horiz else lab["box"][1]) for lab in labels if lab] + [40])
            root["layoutOptions"].update({
                "elk.layered.wrapping.strategy": "MULTI_EDGE", "elk.aspectRatio": "1.6",
                "elk.layered.wrapping.additionalEdgeSpacing":
                    str(40 + (90 if any(e["src"] == e["dst"] for e in self.edges) else 0)),
                "elk.layered.spacing.nodeNodeBetweenLayers": str(round(room + 70)),
                "elk.spacing.nodeNode": str(round(80 * sp))})
        root["layoutOptions"].update({k: str(v).lower() if isinstance(v, bool) else str(v)
                                      for k, v in self.elk_options.items()})
        conts = {None: root}

        def container(zid):
            if zid in conts:
                return conts[zid]
            z = self.zones[zid]
            par = z["parent"] if z["parent"] in self.zones else None
            if par and zid in self._zone_chain(par):   # parent loop (check() reports it)
                par = None
            parent = container(par)
            lw, lh = text_size(z["label"], ZONE_SIZE, HAND)
            # top padding = the band the zone's name slides along (see _draw_zone).
            # (A dummy label node was tried: ELK then parks the name mid-zone and
            # skews the layout. Min-size options are ignored under INCLUDE_CHILDREN.)
            c = {"id": zid, "children": [],
                 "layoutOptions": {
                     **spacing,
                     "elk.padding": f"[top={round(lh + 40)},left=30,bottom=30,right=30]"}}
            parent["children"].append(c)
            conts[zid] = c
            return c

        note_place = "OUTSIDE V_BOTTOM H_CENTER" if horiz else "OUTSIDE V_CENTER H_RIGHT"
        for nid, n in self.nodes.items():
            m = sizes[nid]
            c = container(n["zone"] if n["zone"] in self.zones else None)
            child = {"id": nid, "width": m["w"], "height": m["h"]}
            if m.get("note"):
                nw, nh = m["note_wh"]
                child["labels"] = [{"id": nid + "__note", "text": m["note"], "width": nw, "height": nh,
                                    "layoutOptions": {"elk.nodeLabels.placement": note_place}}]
                child["layoutOptions"] = {"elk.nodeLabels.placement": note_place,
                                          "elk.spacing.labelNode": "6"}
            loop = [lab for e, lab in zip(self.edges, labels) if e["src"] == e["dst"] == nid
                    and e["i"] not in getattr(self, "_hidden", ())]
            if loop:   # reserve the room a self-loop and its label take above the box
                lw = max([lb["w"] for lb in loop if lb] + [60])
                lh = sum(lb["h"] for lb in loop if lb) + 44
                child.setdefault("labels", []).append(
                    {"id": nid + "__loop", "text": "", "width": lw, "height": lh,
                     "layoutOptions": {"elk.nodeLabels.placement": "OUTSIDE V_TOP H_CENTER"}})
                child.setdefault("layoutOptions", {})["elk.nodeLabels.placement"] = "OUTSIDE V_TOP H_CENTER"
            c["children"].append(child)
        known = set(self.nodes) | set(conts) - {None}
        for e, lab in zip(self.edges, labels):
            if e["src"] not in known or e["dst"] not in known or e["i"] in getattr(self, "_hidden", ()) or \
                    e["src"] == e["dst"] or e.get("via"):   # via= edges get our own detour channel
                continue
            ed = {"id": f"e{e['i']}", "sources": [e["src"]], "targets": [e["dst"]]}
            if lab and not wrap:
                ed["labels"] = [{"id": f"e{e['i']}__label", "text": lab["text"],
                                 "width": lab["box"][0], "height": lab["box"][1],
                                 "layoutOptions": {"elk.edgeLabels.inline": "true",
                                                   "elk.edgeLabels.placement": "CENTER"}}]
            root["edges"].append(ed)
        return root

    def layout(self) -> dict:
        with self._view():
            return self._layout_view()

    def _layout_view(self) -> dict:
        """Positions for everything. Grid / tier layouts return the grid geometry
        (engine "grid" | "tiers"); the layered layout returns nodes {id: Box},
        zones, edges [{points, label_center}], notes, w, h (engine "elk" |
        "fallback"). With no direction (or direction="auto") the tier view is
        scored against ELK left-to-right and top-down layouts and the most
        compact landscape board wins."""
        mode = self._mode()
        self._ch_extra = 0
        if mode == "grid":
            self.engine = "grid"
            return self._layout_grid()
        if mode == "layered":
            self._dir = self.direction if self.direction in DIRECTIONS else "right"
            return self._layout_once()
        G = self._fit_width(self._layout_grid())
        self.engine = "tiers"
        if self.direction != "auto" or not have_elk():
            return G
        best = (self._score(G["w"], G["h"], G) * 0.85, "tiers", G, "tiers")
        for dr in ("right", "down"):
            self._dir = dr
            L = self._layout_once()
            sc = self._score(L["w"], L["h"], None)
            if sc < best[0]:
                best = (sc, dr, L, self.engine)
        _, pick, L, self.engine = best
        self._picked = pick
        if pick != "tiers":
            self._dir = pick
        return L

    BUDGET_W, BUDGET_H = 2400, 1300   # a board should fit one wide screen

    def _overflow(self, G) -> float:
        w, h = G["w"] + 90, G["h"] + 150   # + frame margins and title
        return max(0.0, w - self.BUDGET_W) / self.BUDGET_W + max(0.0, h - self.BUDGET_H) / self.BUDGET_H

    def _fit_width(self, G) -> dict:
        """Tier board wider than the budget: try folding the async column into the
        services column (when it is small), tighter gaps, and the external column
        under the data column; keep the variant that fits with fewest crossings."""
        if self._overflow(G) == 0:
            return G
        sig = (tuple(self.nodes), len(self.edges), self.level, self.spacing)
        cached = getattr(self, "_fit_cache", None)
        if cached and cached[0] == sig:
            remap, mul, split = cached[1]
        else:
            tiers = {}
            for n in self.nodes.values():
                t = self._tier_of(n)
                tiers[t] = tiers.get(t, 0) + 1
            opts = []
            if tiers.get(4, 0) <= 2:
                opts.append(({4: 3}, 1.0))
            opts.append(({}, 0.8))
            ext_ok = 5 in tiers and 0 < tiers.get(6, 0) <= 2   # a few providers can sit under the data
            if ext_ok:
                opts.append(({6: 5}, 1.0))
            opts += [({**a, **b}, m) for a, b, m in (({4: 3}, {6: 5}, 1.0), ({4: 3}, {}, 0.8),
                                                      ({4: 3}, {6: 5}, 0.8), ({6: 5}, {}, 0.8))]
            if G["w"] + 90 <= self.BUDGET_W:   # only too tall: spread crowded tiers, tighten
                opts = [({}, 0.8)]
            opts = [(r, m, False) for r, m in opts]
            opts += [({}, 1.0, True), ({}, 0.8, True)]   # every call depth its own column
            best = (self._overflow(G), self._quality(G), G["w"], ({}, 1.0, False))
            for remap, mul, split in opts:
                if (remap.get(4) and tiers.get(4, 0) > 2) or (remap.get(6) and not ext_ok):
                    continue
                G2 = self._variant(remap, mul, split)
                cand = (self._overflow(G2), self._quality(G2), G2["w"], (remap, mul, split))
                if (round(cand[0], 3), cand[1], cand[2]) < (round(best[0], 3), best[1], best[2]):
                    best = cand
            remap, mul, split = best[3]
            self._fit_cache = (sig, (remap, mul, split))
        return G if not remap and mul == 1.0 and not split else self._variant(remap, mul, split)

    def _variant(self, remap: dict, mul: float, split: bool = False) -> dict:
        orig = self.spacing
        self._tier_remap, self.spacing, self._split_all = remap, orig * mul, split
        try:
            return self._layout_grid()
        finally:
            self._tier_remap, self.spacing, self._split_all = {}, orig, False

    def _quality(self, G) -> float:
        """Lower is better: crossings, crowded or misfit labels, long detours."""
        bad = sum(1 for pl in G["placed"] if pl and (pl["bad"] or pl["fit"] < 0))
        length = sum(abs(q[0] - p[0]) + abs(q[1] - p[1]) for r in G["routes"] if r
                     for p, q in zip(r["pts"], r["pts"][1:]))
        return self._crossings(G) + 2 * bad + self._parallel_runs(G["routes"]) + length / 4000

    def _crossings(self, G) -> int:
        segs = [(i, p, q) for i, r in enumerate(G["routes"]) if r for p, q in zip(r["pts"], r["pts"][1:])]
        return sum(1 for a in range(len(segs)) for b in segs[a + 1:]
                   if segs[a][0] != b[0] and self._seg_x(segs[a][1], segs[a][2], b[1], b[2]) == 1)

    def _score(self, w, h, G) -> float:
        """Smaller is better: far from a 16:10 landscape page, and large."""
        aspect = abs(math.log(max(w, 1) / max(h, 1) / 1.6))
        area = (w * h) / max(1, 160000 * max(1, len(self.nodes)))
        return aspect * 2 + area

    def _layout_once(self) -> dict:
        sizes = {k: self._measure_node(n) for k, n in self.nodes.items()}
        labels = []
        for lt in self._label_texts(self.label_wrap, 4):
            txt = lt and lt["text"]
            if not txt:
                labels.append(None)
                continue
            lw, lh = text_size(txt, EDGE_SIZE, HAND)
            det = lt["detail"]
            dw, dh = text_size(det, DETAIL_SIZE, MONO) if det else (0, 0)
            bw = max(lw, dw) + 2 * LABEL_PAD_X
            bh = lh + 2 * LABEL_PAD_Y + (2 * (dh + 4) if det else 0)
            labels.append({"text": txt, "w": lw, "h": lh, "detail": det, "dw": dw, "dh": dh,
                           "box": (round(bw), round(bh))})
        if have_elk() and elk is not None:
            try:
                L = self._layout_elk(sizes, labels)
                self.engine = "elk"
                horiz = self._dir in ("right", "left")
                long = L["w"] / max(L["h"], 1) if horiz else L["h"] / max(L["w"], 1)
                layers = len({round(b.x if horiz else b.y) for b in L["nodes"].values()})
                if long > 2.8 and layers >= 5 and not self.zones:   # a long chain: fold it into rows
                    W = self._layout_elk(sizes, labels, wrap=True)
                    if abs(math.log(W["w"] / max(W["h"], 1) / 1.6)) < abs(math.log(L["w"] / max(L["h"], 1) / 1.6)) - 0.3:
                        L = W
                return L
            except Exception as ex:  # fall through to the pure-python layout
                self.elk_error = str(ex)
        L = self._layout_fallback(sizes, labels)
        self.engine = "fallback"
        return L

    def _layout_elk(self, sizes, labels, wrap: bool = False) -> dict:
        g = elk(self.elk_graph(sizes, labels, wrap))
        nodes, zones, notes = {}, {}, {}

        def walk(c, ox, oy):
            for ch in c.get("children", []):
                x, y = ox + ch.get("x", 0), oy + ch.get("y", 0)
                if ch["id"] in self.zones:
                    zones[ch["id"]] = Box(x, y, ch["width"], ch["height"], None)
                    walk(ch, x, y)
                else:
                    nodes[ch["id"]] = Box(x, y, ch["width"], ch["height"], None)
                    for lb in ch.get("labels", []):
                        if lb.get("id", "").endswith("__note"):
                            notes[ch["id"]] = (x + lb.get("x", 0), y + lb.get("y", 0))
        walk(g, 0, 0)
        by_id = {ed["id"]: ed for ed in g.get("edges", [])}
        edges = []
        for e, lab in zip(self.edges, labels):
            ed = by_id.get(f"e{e['i']}")
            if e["src"] == e["dst"] and e["src"] in nodes and e["i"] not in getattr(self, "_hidden", ()):
                edges.append({"points": self._loop_pts(nodes[e["src"]], "top"), "label_center": None,
                              "loop": "top"})   # our own loop: ELK's self-loops are cramped
                continue
            if not ed:
                edges.append(None)
                continue
            pts = []
            for sec in ed.get("sections", []):
                seq = [sec["startPoint"]] + sec.get("bendPoints", []) + [sec["endPoint"]]
                for p in seq:
                    q = (p["x"], p["y"])
                    if not pts or abs(pts[-1][0] - q[0]) > 0.01 or abs(pts[-1][1] - q[1]) > 0.01:
                        pts.append(q)
            center = None
            if lab and ed.get("labels"):
                lb = ed["labels"][0]
                center = (lb["x"] + lb["width"] / 2, lb["y"] + lb["height"] / 2)
            edges.append({"points": pts, "label_center": center})
        # via= edges: a channel outside everything, cheapest of the side-step variants
        allb = list(nodes.values()) + list(zones.values())
        mini = {"boxes": nodes, "abox": [], "zones": zones}
        nch = {}
        for e, lab in zip(self.edges, labels):
            via = e.get("via")
            ends = {**zones, **nodes}
            if not via or e["src"] not in ends or e["dst"] not in ends or e["src"] == e["dst"] or \
                    e["i"] in getattr(self, "_hidden", ()):
                continue
            k = nch.get(via, 0)
            nch[via] = k + 1
            done = [ed["points"] for ed in edges if ed]
            cands = self._channel_routes(ends[e["src"]], ends[e["dst"]], via, allb, 60 + 44 * k)
            kind, _, _, pts = min(cands, key=lambda c: self._route_cost(c[0], c[3], e["src"], e["dst"], mini, done))
            seg = max(zip(pts, pts[1:]), key=lambda pq: abs(pq[1][0] - pq[0][0]) + abs(pq[1][1] - pq[0][1]))
            edges[e["i"]] = {"points": pts, "label_center": ((seg[0][0] + seg[1][0]) / 2, (seg[0][1] + seg[1][1]) / 2)}
        # snap the whole drawing onto the grid (one global shift keeps orthogonality)
        xs = [b.x for b in list(nodes.values()) + list(zones.values())]
        ys = [b.y for b in list(nodes.values()) + list(zones.values())]
        for ed in edges:
            if ed:
                xs += [p[0] for p in ed["points"]]
                ys += [p[1] for p in ed["points"]]
        for k, (nx, ny) in notes.items():
            xs.append(nx); ys.append(ny)
        for ed, lab in zip(edges, labels):   # a label centered on the outermost edge sticks out
            if ed and lab and ed["label_center"]:
                xs.append(ed["label_center"][0] - lab["box"][0] / 2)
                ys.append(ed["label_center"][1] - lab["box"][1] / 2)
        x0, y0 = min(xs), min(ys)
        return self._normalise(nodes, zones, edges, notes, x0, y0, sizes, labels)

    def _normalise(self, nodes, zones, edges, notes, x0, y0, sizes, labels):
        def sh(p):
            return (round(p[0] - x0), round(p[1] - y0))
        nodes = {k: Box(*sh((b.x, b.y)), round(b.w), round(b.h), None) for k, b in nodes.items()}
        zones = {k: Box(*sh((b.x, b.y)), round(b.w), round(b.h), None) for k, b in zones.items()}
        notes = {k: sh(p) for k, p in notes.items()}
        for ed in edges:
            if ed:
                ed["points"] = [sh(p) for p in ed["points"]]
                if ed["label_center"]:
                    ed["label_center"] = (ed["label_center"][0] - x0, ed["label_center"][1] - y0)
        boxes = list(nodes.values()) + list(zones.values())
        w = max([b.right for b in boxes] + [p[0] + sizes[k]["note_wh"][0] for k, p in notes.items()] +
                [p[0] for ed in edges if ed for p in ed["points"]] + [0])
        h = max([b.bottom for b in boxes] + [p[1] + sizes[k]["note_wh"][1] for k, p in notes.items()] +
                [p[1] for ed in edges if ed for p in ed["points"]] + [0])
        for ed, lab in zip(edges, labels):
            if ed and lab and ed["label_center"]:
                cx, cy = ed["label_center"]
                w = max(w, cx + lab["box"][0] / 2)
                h = max(h, cy + lab["box"][1] / 2)
        return {"nodes": nodes, "zones": zones, "edges": edges, "notes": notes, "sizes": sizes,
                "labels": labels, "w": w, "h": h}

    # -------------------------------------------------------- fallback layout ----
    def _layout_fallback(self, sizes, labels) -> dict:
        """No ELK: longest-path ranks → columns (rows for down/up), nodes grouped
        into one horizontal band per zone so zones never overlap, spec order inside
        a band. Adjacent-rank edges are straight or one Z-bend in the gap; longer
        and backward edges run in their own lane below everything. Computed in
        (along, across) coordinates and mapped to x/y at the end."""
        ids = list(self.nodes)
        out = {k: [] for k in ids}
        for e in self.edges:
            if e["src"] in out and e["dst"] in out and e["src"] != e["dst"]:
                out[e["src"]].append(e["dst"])
        state, back = {}, set()

        def dfs(u):   # back edges of a DFS in spec order = the edges to reverse
            state[u] = 1
            for v in out[u]:
                if state.get(v) == 1:
                    back.add((u, v))
                elif v not in state:
                    dfs(v)
            state[u] = 2
        for k in ids:
            if k not in state:
                dfs(k)
        rank = {k: 0 for k in ids}
        for _ in ids:
            for u in ids:
                for v in out[u]:
                    if (u, v) not in back and rank[v] < rank[u] + 1:
                        rank[v] = rank[u] + 1
        horiz = self._dir in ("right", "left")
        AL, AC = ("w", "h") if horiz else ("h", "w")     # along-rank / across extents
        nr = max(rank.values(), default=0) + 1
        # ---- bands: zone tree in first-appearance order, one band per (zone or root) group
        order = []

        def add_zone(z):
            if z is not None and z not in order:
                if self.zones[z]["parent"] in self.zones:
                    add_zone(self.zones[z]["parent"])
                order.append(z)
        for k in ids:
            if self.nodes[k]["zone"] in self.zones:
                add_zone(self.nodes[k]["zone"])

        def children(z):
            return [c for c in order if self.zones[c]["parent"] == z or
                    (z is None and self.zones[c]["parent"] not in self.zones)]
        groups = []   # (zone, depth) in DFS order; members = nodes whose zone is that zone

        def walk(z, depth):
            groups.append((z, depth))
            for c in children(z):
                walk(c, depth + 1)
        walk(None, 0)
        zlh = {z: text_size(self.zones[z]["label"], ZONE_SIZE, HAND)[1] for z in self.zones}
        GAP_N = 60
        across, cur, prev_chain = {}, 0.0, []
        for z, depth in groups:
            members = [k for k in ids if (self.nodes[k]["zone"] if self.nodes[k]["zone"] in self.zones else None) == z]
            chain = self._zone_chain(z) if z else []
            # close zones we leave, open zones we enter (padding + label room)
            common = 0
            while common < min(len(chain), len(prev_chain)) and chain[common] == prev_chain[common]:
                common += 1
            if members:
                cur += 30 * (len(prev_chain) - common) + sum((zlh[c] + 40 if horiz else 30)
                                                              for c in chain[common:])
                prev_chain = chain
                col_h = {}
                for k in members:
                    r = rank[k]
                    c0 = col_h.get(r, 0.0)
                    across[k] = cur + c0
                    nwh = sizes[k].get("note_wh", (0, 0))
                    note = (nwh[1] if horiz else nwh[0]) + 8 if sizes[k].get("note") else 0
                    col_h[r] = c0 + sizes[k][AC] + note + GAP_N
                cur += max(col_h.values()) - GAP_N + 40
        # ---- along positions: column extents + gaps wide enough for labels
        extent = [max((sizes[k][AL] for k in ids if rank[k] == r), default=0) for r in range(nr)]
        gaps = [140] * nr
        per_gap = {}
        for e, lab in zip(self.edges, labels):
            if e["src"] in rank and e["dst"] in rank and rank[e["dst"]] == rank[e["src"]] + 1:
                r = rank[e["src"]]
                per_gap[r] = per_gap.get(r, 0) + 1
                if lab:   # the label sits on the last leg, after the staggered bends
                    gaps[r] = max(gaps[r], (lab["box"][0] if horiz else lab["box"][1] + 60) + 90)
        for r, n in per_gap.items():
            gaps[r] += 14 * n
        col_a, a = [], 0.0
        for r in range(nr):
            col_a.append(a)
            a += extent[r] + gaps[r]
        pos = {k: (col_a[rank[k]] + (extent[rank[k]] - sizes[k][AL]) / 2, across[k]) for k in ids}
        boxes = {k: (pos[k][0], pos[k][1], sizes[k][AL], sizes[k][AC]) for k in ids}   # a, c, along, across
        # ---- zones: bbox of members (they are contiguous bands), padded
        zb = {}
        for z in sorted(self.zones, key=lambda z: -len(self._zone_chain(z))):
            mk = [k for k in ids if z in self._zone_chain(self.nodes[k]["zone"] or "")]
            if not mk:
                continue
            ms = [boxes[k] for k in mk]
            # each member's across-end includes its own note (below it / right of it)
            ends = [boxes[k][1] + boxes[k][3] + (sizes[k]["note_wh"][1 if horiz else 0] + 8
                                                 if sizes[k].get("note") else 0) for k in mk]
            inner = [zb[c] for c in zb if self.zones[c]["parent"] == z]
            a0 = min([b[0] for b in ms] + [b[0] for b in inner]) - (30 if horiz else zlh[z] + 36)
            a1 = max([b[0] + b[2] for b in ms] + [b[0] + b[2] for b in inner]) + 30
            c0 = min([b[1] for b in ms] + [b[1] for b in inner]) - (zlh[z] + 40 if horiz else 30)
            c1 = max(ends + [b[1] + b[3] for b in inner]) + 30
            zb[z] = (a0, c0, a1 - a0, c1 - c0)
        # ---- edges
        c_max = max([b[1] + b[3] for b in boxes.values()] + [b[1] + b[3] for b in zb.values()] + [0])
        lane = c_max + 50
        adj = [i for i, e in enumerate(self.edges) if e["src"] in rank and e["dst"] in rank
               and rank[e["dst"]] == rank[e["src"]] + 1]
        # spread ports along each side, ordered by where the other end sits
        outs, ins = {}, {}
        for i in adj:
            outs.setdefault(self.edges[i]["src"], []).append(i)
            ins.setdefault(self.edges[i]["dst"], []).append(i)
        port = {}
        for table, end, other in ((outs, "src", "dst"), (ins, "dst", "src")):
            for k, lst in table.items():
                lst.sort(key=lambda i: boxes[self.edges[i][other]][1])
                b = boxes[k]
                for j, i in enumerate(lst):
                    port[(i, end)] = b[1] + b[3] * (j + 1) / (len(lst) + 1)
        gap_slot = {}
        raw, centers = [], []
        for i, (e, lab) in enumerate(zip(self.edges, labels)):
            if e["src"] not in boxes or e["dst"] not in boxes or e["src"] == e["dst"] or \
                    e["i"] in getattr(self, "_hidden", ()):
                raw.append(None)
                centers.append(None)
                continue
            A, B = boxes[e["src"]], boxes[e["dst"]]
            ra, rb = rank[e["src"]], rank[e["dst"]]
            if rb == ra + 1:
                p1 = (A[0] + A[2], port[(i, "src")])
                p2 = (B[0], port[(i, "dst")])
                if abs(p1[1] - p2[1]) < 1:
                    raw.append([p1, p2])
                    centers.append(None)
                else:
                    k = gap_slot[ra] = gap_slot.get(ra, -1) + 1
                    m = col_a[ra] + extent[ra] + 24 + 14 * k
                    raw.append([p1, (m, p1[1]), (m, p2[1]), p2])
                    # on the last leg (down: above where a zone's label band would start)
                    centers.append(((m + p2[0] - (0 if horiz else 60)) / 2, p2[1]))
            else:   # long or backward: drop to a private lane below everything
                pa = (A[0] + A[2] - 10, A[1] + A[3])     # off-center: clear of centered notes
                pb = (B[0] + 10, B[1] + B[3])
                h = (lab["box"][1] if horiz else lab["box"][0]) if lab else 20
                raw.append([pa, (pa[0], lane), (pb[0], lane), pb])
                centers.append(((pa[0] + pb[0]) / 2, lane))
                lane += max(40, h + 16)
        if self._dir in ("right", "down"):
            def M(p):
                return (p[0], p[1]) if horiz else (p[1], p[0])
        else:
            span = col_a[-1] + extent[-1] if col_a else 0

            def M(p):
                return (span - p[0], p[1]) if horiz else (p[1], span - p[0])

        def MB(b):
            (x0, y0), (x1, y1) = M((b[0], b[1])), M((b[0] + b[2], b[1] + b[3]))
            return Box(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0), None)
        nodes = {k: MB(b) for k, b in boxes.items()}
        zones = {z: MB(b) for z, b in zb.items()}
        notes = {}
        for k, b in nodes.items():
            if sizes[k].get("note"):
                nw, nh = sizes[k]["note_wh"]
                notes[k] = (b.cx - nw / 2, b.bottom + 6) if horiz else (b.right + 8, b.cy - nh / 2)
        edges = [{"points": [M(p) for p in r], "label_center": M(c) if c else None} if r else None
                 for r, c in zip(raw, centers)]
        xs = [b.x for b in list(nodes.values()) + list(zones.values())]
        ys = [b.y for b in list(nodes.values()) + list(zones.values())]
        for ed, lab in zip(edges, labels):
            if ed:
                xs += [p[0] for p in ed["points"]]
                ys += [p[1] for p in ed["points"]]
                if lab and ed["label_center"]:
                    xs.append(ed["label_center"][0] - lab["box"][0] / 2)
                    ys.append(ed["label_center"][1] - lab["box"][1] / 2)
        return self._normalise(nodes, zones, edges, notes, min(xs + [0]), min(ys + [0]), sizes, labels)

    # ================================================================ grid engine ==
    # One engine for the composed flows (cells given with at=) and the tier view
    # (cells computed): column widths / row heights come from the content, edges
    # get orthogonal routes that avoid boxes and notes, and gaps grow until no
    # label collides with anything.

    def _mode(self) -> str:
        if self.layout_mode != "auto":
            return self.layout_mode
        if self.nodes and any(n["at"] is not None for n in self.nodes.values()):
            return "grid"
        if self.direction in DIRECTIONS:
            return "layered"
        return "tiers"

    def _tier_of(self, n: dict) -> int:
        return n["tier"] if n.get("tier") is not None else TIER_OF.get(n["kind"], 3)

    def _tier_columns(self, ids) -> dict:
        """Column per node. Tiers order the columns; inside a crowded tier (4+
        nodes) services that call services spread out by call depth, so a call
        chain runs left to right instead of piling up in one column."""
        remap = getattr(self, "_tier_remap", None) or {}
        tier = {k: remap.get(self._tier_of(self.nodes[k]), self._tier_of(self.nodes[k])) for k in ids}
        ins = {k: [] for k in ids}
        outs = {k: [] for k in ids}
        for e in self.edges:
            if e["src"] in tier and e["dst"] in tier and e["src"] != e["dst"]:
                ins[e["dst"]].append(e["src"])
                outs[e["src"]].append(e["dst"])
        # a box fed only from a later tier moves up to it (a queue's consumer, a k8s
        # Service behind its Ingress) — unless it answers back to an earlier tier
        base = dict(tier)   # one pass on the declared tiers: bumps never cascade round a cycle
        for k in ids:
            if self.nodes[k].get("tier") is not None or base[k] == 0 or not ins[k]:
                continue
            lo = min(base[v] for v in ins[k])
            if lo > base[k] and not any(base[v] < base[k] for v in outs[k]):
                tier[k] = lo
        depth = {k: 0 for k in ids}
        for t in set(tier.values()):
            members = [k for k in ids if tier[k] == t]
            intra = {k: [v for v in outs[k] if tier[v] == t] for k in members}
            if (len(members) < 4 and not getattr(self, "_split_all", False)) or not any(intra.values()):
                continue
            state, back = {}, set()

            def dfs(u):
                state[u] = 1
                for v in intra[u]:
                    if state.get(v) == 1:
                        back.add((u, v))
                    elif v not in state:
                        dfs(v)
                state[u] = 2
            for k in members:
                if k not in state:
                    dfs(k)
            for _ in members:   # longest path over forward intra-tier calls
                for u in members:
                    for v in intra[u]:
                        if (u, v) not in back and depth[v] < depth[u] + 1:
                            depth[v] = depth[u] + 1
        # a long chain split level by level becomes a strip: group consecutive levels
        # when that brings the board much closer to a landscape page
        def columns(m):
            return {k: (tier[k], depth[k] // m) for k in ids}

        def aspect_cost(cols):
            groups = {}
            for k, c in cols.items():
                groups.setdefault(c, []).append(k)
            w = sum(max(220, max(len(self.nodes[k]["label"]) * 11 + 80 for k in g)) + 200 for g in groups.values())
            h = max(len(g) for g in groups.values()) * 160 + 80
            return abs(math.log(w / h / 1.8))
        best_m, best_c = 1, aspect_cost(columns(1))
        for m in (range(2, max(depth.values(), default=0) + 2) if not getattr(self, "_split_all", False) else ()):
            c = aspect_cost(columns(m))
            if c < best_c - 0.3:
                best_m, best_c = m, c
        cols = columns(best_m)
        keys = sorted(set(cols.values()))
        return {k: keys.index(cols[k]) for k in ids}

    def _tier_cells(self) -> dict:
        """Columns by tier; zones become contiguous blocks of rows (within the
        columns they span), nodes sit on the row of the neighbours they talk to."""
        ids = list(self.nodes)
        order = {k: i for i, k in enumerate(ids)}
        col = self._tier_columns(ids)
        adj = {k: [] for k in ids}
        for e in self.edges:
            if e["src"] in adj and e["dst"] in adj and e["src"] != e["dst"]:
                adj[e["src"]].append(e["dst"])
                adj[e["dst"]].append(e["src"])

        def zone_of(k):
            z = self.nodes[k]["zone"]
            return z if z in self.zones else None

        def parent_of(z):
            p = self.zones[z]["parent"]
            return p if p in self.zones and z not in self._zone_chain(p) else None

        def members(z):
            return [k for k in ids if z in self._zone_chain(zone_of(k) or "")]

        def median(v):
            v = sorted(v)
            return v[len(v) // 2] if v else 0

        def block(z):
            cells, rects, occ = {}, {}, {}
            direct = [k for k in ids if zone_of(k) == z]
            subz = [c for c in self.zones if parent_of(c) == z and members(c)]
            units = [(order[k], "n", k) for k in direct] + \
                    [(min(order[m] for m in members(c)), "z", c) for c in subz]

            def nearest(pref, ok):
                for d in range(0, 200):
                    for r in ((pref + d, pref - d) if d else (pref,)):
                        if r >= 0 and ok(r):
                            return r
                return 0

            for _, kind, u in sorted(units):
                if kind == "n":
                    c = col[u]
                    nb = [cells[v][1] for v in adj[u] if v in cells]
                    r = nearest(median(nb), lambda r: (c, r) not in occ)
                    cells[u] = (c, r)
                    occ[(c, r)] = u
                else:
                    sc, sr, (c0, c1, nrows) = block(u)
                    prefs = [cells[v][1] - sc[m][1] for m in sc for v in adj[m] if v in cells]
                    r0 = nearest(median(prefs), lambda r: all((c, rr) not in occ for c in range(c0, c1 + 1)
                                                              for rr in range(r, r + nrows)))
                    for m, (c, r) in sc.items():
                        cells[m] = (c, r + r0)
                    for zz, (a0, b0, a1, b1) in sr.items():
                        rects[zz] = (a0, b0 + r0, a1, b1 + r0)
                    rects[u] = (c0, r0, c1, r0 + nrows - 1)
                    for c in range(c0, c1 + 1):
                        for rr in range(r0, r0 + nrows):
                            occ[(c, rr)] = u

            def cost(u, r):
                t = 0.0
                for v in adj[u]:
                    if v in cells and v != u:
                        cv, rv = cells[v]
                        if cv == col[u]:
                            t += abs(r - rv) - 1 if rv != r else 5
                        else:
                            t += abs(r - rv) * 1.5
                            if rv == r and any((c, r) in occ for c in range(min(cv, col[u]) + 1, max(cv, col[u]))):
                                t += 3   # straight line blocked by a box in between
                # keep the declared order inside a column, so adding an unrelated edge
                # doesn't swap whole groups around
                for v, (cv, rv) in cells.items():
                    if v != u and cv == col[u] and (order[v] < order[u]) != (rv < r):
                        t += 0.75
                return t + 0.01 * r
            for _ in range(3):   # local search: move direct nodes to rows that straighten edges
                moved = False
                for u in direct:
                    c, r = cells[u]
                    best = (cost(u, r), r)
                    top = max([rr for (_, rr) in occ] + [0]) + 1
                    for rr in range(0, top + 1):
                        if rr != r and (c, rr) not in occ:
                            cst = cost(u, rr)
                            if cst < best[0] - 1e-9:
                                best = (cst, rr)
                    if best[1] != r:
                        del occ[(c, r)]
                        cells[u] = (c, best[1])
                        occ[(c, best[1])] = u
                        moved = True
                if not moved:
                    break
            if not cells:
                return {}, {}, (0, 0, 0)
            rmin = min(r for _, r in cells.values())
            cells = {k: (c, r - rmin) for k, (c, r) in cells.items()}
            rects = {k: (a0, b0 - rmin, a1, b1 - rmin) for k, (a0, b0, a1, b1) in rects.items()}
            cs = [c for c, _ in cells.values()]
            return cells, rects, (min(cs), max(cs), max(r for _, r in cells.values()) + 1)

        cells, _, _ = block(None)
        rows = sorted({r for _, r in cells.values()})
        return {k: (c, rows.index(r)) for k, (c, r) in cells.items()}

    # ---- measuring the extras ----
    def _ann_blocks(self, sizes: dict) -> list[dict]:
        """Records / steps / notes (+ node notes, image captions) as measured blocks."""
        out = []
        for a in self.anns:
            if a["target"] not in self.nodes:
                continue
            if a["kind"] == "record" and self.level >= 2:
                tw, th = text_size(a["title"], REC_SIZE, HAND)
                fw, fh = text_size(a["fields"], REC_MONO, MONO) if a["fields"] else (0, 0)
                out.append({**a, "w": max(tw, fw), "h": th + (fh + 4 if a["fields"] else 0)})
            elif a["kind"] == "steps" and self.level >= 2:
                w = h = 0
                for t, det, _ in a["items"]:
                    tw, th = text_size(f"{a['start']}  {t}", REC_SIZE, HAND)
                    dw, dh = text_size(det, REC_MONO, MONO) if det else (0, 0)
                    w = max(w, tw, dw + 22)
                    h += th + (dh + 2 if det else 0) + 12
                out.append({**a, "w": w, "h": h - 12})
            elif a["kind"] == "note" and self.level >= 3:
                tw, th = text_size(a["text"], REC_MONO if a["mono"] else NOTE_SIZE, MONO if a["mono"] else HAND)
                out.append({**a, "w": tw, "h": th})
        for k, n in self.nodes.items():
            m = sizes[k]
            if m.get("note"):
                tw, th = m["note_wh"]
                out.append({"kind": "note", "target": k, "text": m["note"], "side": "auto", "tone": "muted",
                            "mono": False, "w": tw, "h": th})
            if n["kind"] == "image" and n["label"]:
                tw, th = text_size(n["label"], 16, HAND)
                out.append({"kind": "caption", "target": k, "text": n["label"], "side": "above", "w": tw,
                            "h": th, "tone": None})
        return out

    def _edge_labels(self) -> list:
        free = (self.labels or ("free" if self._mode() == "grid" else "bound")) == "free"
        wrap = max(self.label_wrap, 320) if free else self.label_wrap
        out = []
        # flows carry the request detail at L3; architecture views keep it for L4+
        for lt in self._label_texts(wrap, 3 if self._mode() == "grid" else 4):
            txt = lt and lt["text"]
            if not txt:
                out.append(None)
                continue
            lw, lh = text_size(txt, EDGE_SIZE, HAND)
            det = lt["detail"]
            dw, dh = text_size(det, DETAIL_SIZE, MONO) if det else (0, 0)
            out.append({"text": txt, "w": lw, "h": lh, "detail": det, "dw": dw, "dh": dh, "free": free,
                        "bw": max(lw, dw), "bh": lh + (dh + 4 if det else 0)})
        return out

    # ---- the layout itself ----
    def _layout_grid(self) -> dict:
        sizes = {k: self._measure_node(n) for k, n in self.nodes.items()}
        cells = self._cells()
        anns = self._ann_blocks(sizes)
        labels = self._edge_labels()
        ncols = max([c for c, _ in cells.values()] + [0]) + 1
        nrows = max([r for _, r in cells.values()] + [0]) + 1
        sp = self.spacing
        colgap = [round(100 * sp)] * max(ncols - 1, 0)
        rowgap = [round(64 * sp)] * max(nrows - 1, 0)
        for a in anns:   # decide "auto" sides from where the edges attach (first pass ignores notes)
            a["_side"] = a["side"] if a["side"] != "auto" else "below"
        G = self._grid_geometry(cells, sizes, anns, colgap, rowgap, ncols, nrows)
        first = self._route_all(G, cells, notes=False)
        self._pick_ann_sides(anns, first, G)
        # a side carrying many arrows gets room for them ~26 px apart
        count = {}
        for i, r in enumerate(first):
            if r and r["kind"] != "loop":
                count[(self.edges[i]["src"], r["ss"])] = count.get((self.edges[i]["src"], r["ss"]), 0) + 1
                count[(self.edges[i]["dst"], r["ts"])] = count.get((self.edges[i]["dst"], r["ts"]), 0) + 1
        for (k, side), c in count.items():
            if k in sizes and c > 2 and sizes[k]["shape"] in ("box", "cylinder", "queue", "card"):
                need = math.ceil((26 * (c - 1) + 40) / GRID) * GRID
                dim = "h" if side in ("left", "right") else "w"
                sizes[k][dim] = max(sizes[k][dim], need)
        best, patience = None, 3
        for it in range(12):
            G = self._grid_geometry(cells, sizes, anns, colgap, rowgap, ncols, nrows)
            routes = self._route_all(G, cells)
            placed = self._place_labels(G, routes, labels)
            grow = self._collisions(G, routes, placed, labels, cells, ncols, nrows)
            bad = sum(1 for pl in placed if pl and (pl["bad"] or pl["fit"] < 0)) + self._parallel_runs(routes)
            if best is None or bad < best[0]:
                best = (bad, list(colgap), list(rowgap), self._ch_extra, (G, routes, placed))
                patience = 3
            else:
                patience -= 1
            if not grow or patience == 0:
                break
            for (axis, i), dv in grow.items():   # open the gap the crowded label sits in
                if axis == "c" and i < len(colgap):
                    colgap[i] += dv
                elif axis == "r" and i < len(rowgap):
                    rowgap[i] += dv
                elif axis == "ch":
                    self._ch_extra += dv
        _, colgap, rowgap, self._ch_extra, (G, routes, placed) = best
        G["routes"], G["placed"], G["labels"], G["anns"], G["sizes"] = routes, placed, labels, anns, sizes
        G["outcomes"] = self._place_outcomes(G, routes, placed)
        return self._grid_bounds(G)

    def _cells(self) -> dict:
        if self._mode() == "grid":
            return {k: tuple(n["at"]) for k, n in self.nodes.items() if n["at"] is not None}
        return self._tier_cells()

    def _grid_geometry(self, cells, sizes, anns, colgap, rowgap, ncols, nrows) -> dict:
        W = [0.0] * ncols
        H = [0.0] * nrows
        for k, (c, r) in cells.items():
            W[c] = max(W[c], sizes[k]["w"])
            H[r] = max(H[r], sizes[k]["h"])
        L, R, T, B = [0.0] * ncols, [0.0] * ncols, [0.0] * nrows, [0.0] * nrows
        by_t = {}
        for a in anns:
            by_t.setdefault((a["target"], a["_side"]), []).append(a)
        for (k, side), lst in by_t.items():
            if k not in cells:
                continue
            c, r = cells[k]
            m = sizes[k]
            ox, oy = (W[c] - m["w"]) / 2, (H[r] - m["h"]) / 2
            stack_h = sum(a["h"] for a in lst) + 10 * (len(lst) - 1)
            widest = max(a["w"] for a in lst)
            if side == "below":
                B[r] = max(B[r], stack_h + 14 - oy)
                R[c] = max(R[c], ox + widest - W[c] if lst[0]["kind"] != "caption" else 0)
            elif side == "above":
                T[r] = max(T[r], stack_h + 12 - oy)
                over = (widest - m["w"]) / 2 - ox if lst[0]["kind"] == "caption" else ox + widest - W[c]
                R[c] = max(R[c], over)
                if lst[0]["kind"] == "caption":
                    L[c] = max(L[c], over)
            elif side == "right":
                R[c] = max(R[c], widest + 18 - ox)
                B[r] = max(B[r], stack_h - m["h"] - oy)
            elif side == "left":
                L[c] = max(L[c], widest + 18 - ox)
                B[r] = max(B[r], stack_h - m["h"] - oy)
        # zone padding on the boundary columns / rows of each zone
        zspan = self._zone_spans(cells)
        for z, (c0, r0, c1, r1) in zspan.items():
            lh = text_size(self.zones[z]["label"], ZONE_SIZE, HAND)[1]
            zp = 24 * self.spacing
            L[c0] += zp
            R[c1] += zp
            T[r0] += lh + 28 * self.spacing
            B[r1] += zp
        xs, ys = [], []
        x = 0.0
        for c in range(ncols):
            x += L[c]
            xs.append(x)
            x += W[c] + R[c] + (colgap[c] if c < ncols - 1 else 0)
        y = 0.0
        for r in range(nrows):
            y += T[r]
            ys.append(y)
            y += H[r] + B[r] + (rowgap[r] if r < nrows - 1 else 0)
        boxes = {}
        for k, (c, r) in cells.items():
            m = sizes[k]
            boxes[k] = Box(xs[c] + (W[c] - m["w"]) / 2, ys[r] + (H[r] - m["h"]) / 2, m["w"], m["h"], None)
        abox = []
        for (k, side), lst in by_t.items():
            if k not in boxes:
                continue
            b = boxes[k]
            yy = b.bottom + 12 if side == "below" else None
            if side == "above":
                yy = b.y - 10 - (sum(a["h"] for a in lst) + 10 * (len(lst) - 1))
            if side in ("left", "right"):
                yy = b.y + max(0, (b.h - (sum(a["h"] for a in lst) + 10 * (len(lst) - 1))) / 2)
            for a in lst:
                if side == "right":
                    ax = b.right + 18
                elif side == "left":
                    ax = b.x - 18 - a["w"]
                elif a["kind"] == "caption":
                    ax = b.cx - a["w"] / 2
                else:
                    ax = b.x
                abox.append({**a, "box": Box(ax, yy, a["w"], a["h"], None)})
                yy += a["h"] + 10
        # column / row bands (for gap lookups)
        cband = [(xs[c] - L[c], xs[c] + W[c] + R[c]) for c in range(ncols)]
        rband = [(ys[r] - T[r], ys[r] + H[r] + B[r]) for r in range(nrows)]
        zrects = self._zone_rects(cells, boxes, abox, zspan)
        return {"boxes": boxes, "abox": abox, "cband": cband, "rband": rband, "zones": zrects,
                "colgap": list(colgap), "rowgap": list(rowgap)}

    def _zone_spans(self, cells) -> dict:
        out = {}
        for z in self.zones:
            ms = [cells[k] for k, n in self.nodes.items() if k in cells and z in self._zone_chain(n["zone"] or "")]
            if ms:
                out[z] = (min(c for c, _ in ms), min(r for _, r in ms), max(c for c, _ in ms), max(r for _, r in ms))
        return out

    def _zone_rects(self, cells, boxes, abox, zspan) -> dict:
        rects = {}
        for z in sorted(zspan, key=lambda z: -len(self._zone_chain(z))):
            ks = [k for k, n in self.nodes.items() if k in boxes and z in self._zone_chain(n["zone"] or "")]
            bb = [boxes[k] for k in ks] + [a["box"] for a in abox if a["target"] in ks]
            bb += [rects[c] for c in rects if self.zones[c]["parent"] == z]
            if not bb:
                continue
            lh = text_size(self.zones[z]["label"], ZONE_SIZE, HAND)[1]
            x0 = min(b.x for b in bb) - 20
            y0 = min(b.y for b in bb) - lh - 24
            x1 = max(b.right for b in bb) + 20
            y1 = max(b.bottom for b in bb) + 20
            lw = text_size(self.zones[z]["label"], ZONE_SIZE, HAND)[0]
            rects[z] = Box(x0, y0, max(x1 - x0, lw + 40), y1 - y0, None)
        return rects

    # ---- routing ----
    @staticmethod
    def _port(b: Box, side: str, off: float = 0.0):
        return {"left": (b.x, b.cy + off), "right": (b.right, b.cy + off),
                "top": (b.cx + off, b.y), "bottom": (b.cx + off, b.bottom)}[side]

    def _candidates(self, s: Box, t: Box, via, G, ch_index):
        """Possible orthogonal routes s → t as (kind, src_side, dst_side, points)."""
        out = []
        P = self._port
        allb = list(G["boxes"].values()) + [a["box"] for a in G["abox"]] + list(G["zones"].values())
        if via:
            return self._channel_routes(s, t, via, allb, 50 + 44 * ch_index + getattr(self, "_ch_extra", 0))
        right, down = t.cx > s.cx, t.cy > s.cy
        hs, ht = ("right", "left") if right else ("left", "right")
        vs, vt = ("bottom", "top") if down else ("top", "bottom")
        lo, hi = max(s.y, t.y), min(s.bottom, t.bottom)
        if hi - lo >= 16 and (t.x >= s.right + 10 or s.x >= t.right + 10):
            y = s.cy if lo + 8 <= s.cy <= hi - 8 else (t.cy if lo + 8 <= t.cy <= hi - 8 else (lo + hi) / 2)
            out.append(("sh", hs, ht, [(P(s, hs)[0], y), (P(t, ht)[0], y)]))
        lo, hi = max(s.x, t.x), min(s.right, t.right)
        if hi - lo >= 16 and (t.y >= s.bottom + 10 or s.y >= t.bottom + 10):
            x = s.cx if lo + 8 <= s.cx <= hi - 8 else (t.cx if lo + 8 <= t.cx <= hi - 8 else (lo + hi) / 2)
            out.append(("sv", vs, vt, [(x, P(s, vs)[1]), (x, P(t, vt)[1])]))
        if (t.cx > s.right + 10 or t.cx < s.x - 10) and (s.cy < t.y - 10 or s.cy > t.bottom + 10):
            p1, p2 = P(s, hs), P(t, vt)
            out.append(("hv", hs, vt, [p1, (p2[0], p1[1]), p2]))
        if (t.cy > s.bottom + 10 or t.cy < s.y - 10) and (s.cx < t.x - 10 or s.cx > t.right + 10):
            p1, p2 = P(s, vs), P(t, ht)
            out.append(("vh", vs, ht, [p1, (p1[0], p2[1]), p2]))
        if t.x >= s.right + 30 or s.x >= t.right + 30:
            p1, p2 = P(s, hs), P(t, ht)
            for f in (0.5, 0.3, 0.7, 0.15, 0.85):   # staggered so parallel Z-routes don't share a leg
                mx = p1[0] + (p2[0] - p1[0]) * f
                out.append(("hvh", hs, ht, [p1, (mx, p1[1]), (mx, p2[1]), p2]))
        if t.y >= s.bottom + 30 or s.y >= t.bottom + 30:
            p1, p2 = P(s, vs), P(t, vt)
            for f in (0.5, 0.3, 0.7, 0.15, 0.85):
                my = p1[1] + (p2[1] - p1[1]) * f
                out.append(("vhv", vs, vt, [p1, (p1[0], my), (p2[0], my), p2]))
        # U-routes: out and back in on the same side through the neighbouring gap —
        # how a line hops over a box that sits between two boxes on one row/column
        for side, sgn in (("top", -1), ("bottom", 1)):
            p1, p2 = P(s, side), P(t, side)
            for k in (34, 58, 82, 106):
                yy = (min(s.y, t.y) - k) if sgn < 0 else (max(s.bottom, t.bottom) + k)
                if abs(p1[0] - p2[0]) > 20:
                    out.append(("u", side, side, [p1, (p1[0], yy), (p2[0], yy), p2]))
        for side, sgn in (("left", -1), ("right", 1)):
            p1, p2 = P(s, side), P(t, side)
            for k in (34, 58, 82, 106):
                xx = (min(s.x, t.x) - k) if sgn < 0 else (max(s.right, t.right) + k)
                if abs(p1[1] - p2[1]) > 20:
                    out.append(("u", side, side, [p1, (xx, p1[1]), (xx, p2[1]), p2]))
        for side in ("bottom", "top"):   # last resorts: around everything
            out += self._channel_routes(s, t, side, allb, 50 + 44 * ch_index + getattr(self, "_ch_extra", 0))
        return out

    def _channel_routes(self, s: Box, t: Box, via: str, allb, ext: float) -> list:
        """Routes through a channel outside everything (the return loop). Each end
        either drops straight out of the channel-facing side or side-steps out of
        a neighbouring side first, so the loop never runs through what sits
        between the box and the channel."""
        P = self._port
        vert = via in ("bottom", "top")
        if via == "bottom":
            ch = max(b.bottom for b in allb) + ext
        elif via == "top":
            ch = min(b.y for b in allb) - ext
        elif via == "right":
            ch = max(b.right for b in allb) + ext
        else:
            ch = min(b.x for b in allb) - ext
        side_steps = ("right", "left") if vert else ("bottom", "top")

        def ends(b):
            out = [(via, [P(b, via)])]
            for sd in side_steps:
                p = P(b, sd)
                d = 28 if sd in ("right", "bottom") else -28
                q = (p[0] + d, p[1]) if vert else (p[0], p[1] + d)
                out.append((sd, [p, q]))
            return out
        res = []
        for ss, a in ends(s):
            for ts, b in ends(t):
                lead = a[-1]
                tail = b[-1]
                if vert:
                    mid = [(lead[0], ch), (tail[0], ch)]
                else:
                    mid = [(ch, lead[1]), (ch, tail[1])]
                res.append(("ch-" + via, ss, ts, self._orthogonalize(a + mid + b[::-1])))
        return res

    @staticmethod
    def _seg_cross_box(p, q, b: Box, pad: float = 6) -> bool:
        x0, y0, x1, y1 = b.x - pad, b.y - pad, b.right + pad, b.bottom + pad
        if abs(p[1] - q[1]) < 0.5:   # horizontal
            return y0 < p[1] < y1 and min(p[0], q[0]) < x1 and max(p[0], q[0]) > x0
        if abs(p[0] - q[0]) < 0.5:
            return x0 < p[0] < x1 and min(p[1], q[1]) < y1 and max(p[1], q[1]) > y0
        return _seg_hits(p, q, (x0, y0, x1, y1))

    @staticmethod
    def _seg_x(p, q, a, b) -> int:
        """2 for overlapping collinear segments, 1 for a proper crossing, else 0."""
        ph, ah = abs(p[1] - q[1]) < 0.5, abs(a[1] - b[1]) < 0.5
        if ph and ah:
            ov = min(max(p[0], q[0]), max(a[0], b[0])) - max(min(p[0], q[0]), min(a[0], b[0]))
            gap = abs(p[1] - a[1])
            return 2 if gap < 6 and ov > 2 else (4 if gap < 16 and ov > 40 else 0)
        if not ph and not ah:
            ov = min(max(p[1], q[1]), max(a[1], b[1])) - max(min(p[1], q[1]), min(a[1], b[1]))
            gap = abs(p[0] - a[0])
            return 2 if gap < 6 and ov > 2 else (4 if gap < 16 and ov > 40 else 0)
        if ph:
            p, q, a, b = a, b, p, q   # make (p, q) vertical, (a, b) horizontal
        x, y = p[0], a[1]
        if min(a[0], b[0]) + 1 < x < max(a[0], b[0]) - 1 and min(p[1], q[1]) + 1 < y < max(p[1], q[1]) - 1:
            return 1
        return 0

    def _route_cost(self, kind, pts, sid, tid, G, done, notes: bool = True) -> float:
        cost = 0.0
        segs = list(zip(pts, pts[1:]))
        for k, b in G["boxes"].items():
            for i, (p, q) in enumerate(segs):
                if k == sid and i == 0 or k == tid and i == len(segs) - 1:
                    continue
                if self._seg_cross_box(p, q, b, pad=4 if k in (sid, tid) else 10):
                    cost += 2000
        for a in (G["abox"] if notes else []):
            for p, q in segs:
                if self._seg_cross_box(p, q, a["box"], pad=4):
                    cost += 600
        for other in done:
            osegs = list(zip(other, other[1:]))
            for i, (p, q) in enumerate(segs):
                for j, (a, b) in enumerate(osegs):
                    x = self._seg_x(p, q, a, b)
                    if x == 2:   # two ends on the same port: _spread_ports separates them
                        mine = ([pts[0]] if i == 0 else []) + ([pts[-1]] if i == len(segs) - 1 else [])
                        theirs = ([other[0]] if j == 0 else []) + ([other[-1]] if j == len(osegs) - 1 else [])
                        if any(_near(m, t) for m in mine for t in theirs):
                            x = 3
                    # 1 crossing · 2 shared run (reads as one path: never) · 3 same port · 4 alongside
                    cost += {1: 150, 2: 3000, 3: 30, 4: 150}.get(x, 0)
        for z, zb in G["zones"].items():   # through a zone neither end belongs to: go round it
            if z in (sid, tid):
                continue
            inside = {k for k, n in self.nodes.items() if z in self._zone_chain(n["zone"] or "")}
            if sid in inside or tid in inside:
                continue
            inner = Box(zb.x + 6, zb.y + 6, zb.w - 12, zb.h - 12, None)
            if any(self._seg_cross_box(p, q, inner, pad=0) for p, q in segs):
                cost += 300
        length = sum(abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in segs)
        return cost + length / 8 + 30 * (len(pts) - 2) + (250 if kind.startswith("ch") else 0)

    def _route_all(self, G, cells, notes: bool = True) -> list:
        boxes = {**G["zones"], **G["boxes"]}   # an edge may end on a zone
        routes, done, chn = [], [], {}
        order = sorted(range(len(self.edges)), key=lambda i: (self.edges[i]["via"] is not None, i))
        res = [None] * len(self.edges)
        hidden = getattr(self, "_hidden", set())
        loops = []
        for i in order:
            e = self.edges[i]
            if e["src"] not in boxes or e["dst"] not in boxes or i in hidden:
                continue
            if e["src"] == e["dst"]:
                loops.append(i)
                continue
            s, t = boxes[e["src"]], boxes[e["dst"]]
            k = chn.get(e["via"], 0) if e["via"] else max(chn.values(), default=0)
            cands = self._candidates(s, t, e["via"], G, k)
            best = min(cands, key=lambda c: self._route_cost(c[0], c[3], e["src"], e["dst"], G, done, notes))
            if best[0].startswith("ch"):
                chn[best[0][3:]] = chn.get(best[0][3:], 0) + 1
            res[i] = {"kind": best[0], "ss": best[1], "ts": best[2], "pts": best[3]}
            res[i]["_cands"], res[i]["_k"] = cands, k
            done.append(best[3])
        # rip up and re-route: an edge routed early never saw the ones after it, so give
        # each edge that crosses or rides along another a second choice against all others
        for _ in range(2):
            changed = False
            for i in order:
                r = res[i]
                if not r or r["kind"] == "loop":
                    continue
                e = self.edges[i]
                others = [res[j]["pts"] for j in order if j != i and res[j] and "_cands" in res[j]]
                now = self._route_cost(r["kind"], r["pts"], e["src"], e["dst"], G, others, notes)
                if now < 100:
                    continue
                c = min(r["_cands"], key=lambda c: self._route_cost(c[0], c[3], e["src"], e["dst"], G, others, notes))
                if self._route_cost(c[0], c[3], e["src"], e["dst"], G, others, notes) < now - 1:
                    res[i] = {"kind": c[0], "ss": c[1], "ts": c[2], "pts": c[3], "_cands": r["_cands"], "_k": r["_k"]}
                    changed = True
            if not changed:
                break
        for r in res:
            if r:
                r.pop("_cands", None)
                r.pop("_k", None)
        self._spread_ports(res, boxes)
        for i in loops:   # self-transitions: a small loop on the quietest side
            k = self.edges[i]["src"]
            used = [r[s_] for j, r in enumerate(res) if r for s_, end in (("ss", "src"), ("ts", "dst"))
                    if self.edges[j][end] == k]
            side = min(("top", "right", "bottom", "left"), key=lambda sd: (used.count(sd), sd != "top"))
            b = boxes[k]
            res[i] = {"kind": "loop", "ss": side, "ts": side, "pts": self._loop_pts(b, side)}
        return res

    @staticmethod
    def _loop_pts(b: Box, side: str, out: float = 36, half: float = 22):
        if side == "top":
            return [(b.cx - half, b.y), (b.cx - half, b.y - out), (b.cx + half, b.y - out), (b.cx + half, b.y)]
        if side == "bottom":
            return [(b.cx + half, b.bottom), (b.cx + half, b.bottom + out), (b.cx - half, b.bottom + out),
                    (b.cx - half, b.bottom)]
        if side == "right":
            return [(b.right, b.cy - half), (b.right + out, b.cy - half), (b.right + out, b.cy + half),
                    (b.right, b.cy + half)]
        return [(b.x, b.cy + half), (b.x - out, b.cy + half), (b.x - out, b.cy - half), (b.x, b.cy - half)]

    def _spread_ports(self, res, boxes):
        """Several arrows on one side of a box: give each its own port, ordered so
        the bends nest instead of crossing (shallow turns on the side they head to)."""
        ends = {}
        for i, r in enumerate(res):
            if not r:
                continue
            e = self.edges[i]
            ends.setdefault((e["src"], r["ss"]), []).append((i, 0))
            ends.setdefault((e["dst"], r["ts"]), []).append((i, -1))
        for (k, side), lst in ends.items():
            if len(lst) < 2:
                continue
            b = boxes[k]
            horiz_side = side in ("top", "bottom")
            span = b.w if horiz_side else b.h
            keys = []
            for i, end in lst:
                pts = res[i]["pts"] if end == 0 else res[i]["pts"][::-1]
                p0, p1 = pts[0], pts[1]
                depth = abs(p1[1] - p0[1]) if horiz_side else abs(p1[0] - p0[0])
                if len(pts) > 2:
                    p2 = pts[2]
                    turn = (p2[0] - p1[0]) if horiz_side else (p2[1] - p1[1])
                else:
                    turn = 0
                d = -1 if turn < -0.5 else (1 if turn > 0.5 else 0)
                keys.append(((d, depth if d < 0 else (-depth if d > 0 else 0)), i, end))
            keys.sort()
            n = len(keys)
            step = min(30.0, (span - 28) / max(n - 1, 1))
            for j, (_, i, end) in enumerate(keys):
                off = (j - (n - 1) / 2) * step
                pts = list(res[i]["pts"])
                idx = 0 if end == 0 else len(pts) - 1
                nxt = 1 if end == 0 else len(pts) - 2
                px, py = pts[idx]
                if horiz_side:
                    nx = b.cx + off
                    pts[idx] = (nx, py)
                    if abs(pts[nxt][0] - px) < 0.5:
                        pts[nxt] = (nx, pts[nxt][1])
                else:
                    ny = b.cy + off
                    pts[idx] = (px, ny)
                    if abs(pts[nxt][1] - py) < 0.5:
                        pts[nxt] = (pts[nxt][0], ny)
                res[i]["pts"] = self._orthogonalize(pts)

    @staticmethod
    def _orthogonalize(pts):
        """After a port moved, re-square any segment that went diagonal."""
        out = [pts[0]]
        for p in pts[1:]:
            q = out[-1]
            if abs(q[0] - p[0]) > 0.5 and abs(q[1] - p[1]) > 0.5:
                mx = (q[0] + p[0]) / 2
                out += [(mx, q[1]), (mx, p[1])]
            out.append(p)
        return out

    def _pick_ann_sides(self, anns, routes, G) -> bool:
        """'auto' notes go on a side of their box that no arrow uses."""
        used = {}
        for i, r in enumerate(routes):
            if r:
                e = self.edges[i]
                used.setdefault(e["src"], set()).add(r["ss"])
                used.setdefault(e["dst"], set()).add(r["ts"])
        segs = [(p, q) for r in routes if r for p, q in zip(r["pts"], r["pts"][1:])]
        changed = False
        for a in anns:
            if a["side"] != "auto":
                continue
            u = used.get(a["target"], set())
            b = G["boxes"].get(a["target"])
            order = ("below", "above", "right", "left")

            def crossed(side):   # would an arrow (routed ignoring notes) run through it there?
                if b is None:
                    return False
                w, h = a["w"], a["h"]
                box = {"below": Box(b.x, b.bottom + 12, w, h, None), "above": Box(b.x, b.y - 10 - h, w, h, None),
                       "right": Box(b.right + 18, b.y, w, h, None), "left": Box(b.x - 18 - w, b.y, w, h, None)}[side]
                return any(self._seg_cross_box(p, q, box, pad=4) for p, q in segs)
            free = [s_ for s_ in order if {"below": "bottom", "above": "top"}.get(s_, s_) not in u]
            side = next((s_ for s_ in free if not crossed(s_)), free[0] if free else "below")
            if side != a["_side"]:
                a["_side"] = side
                changed = True
        return changed

    # ---- labels ----
    def _place_labels(self, G, routes, labels) -> list:
        placed = []
        taken = []
        obst = list(G["boxes"].values()) + [a["box"] for a in G["abox"]]
        borders = []   # zone outlines: a label must not sit on a dashed line
        for z in G["zones"].values():
            borders += [((z.x, z.y), (z.right, z.y)), ((z.x, z.bottom), (z.right, z.bottom)),
                        ((z.x, z.y), (z.x, z.bottom)), ((z.right, z.y), (z.right, z.bottom))]
        for i, (r, lab) in enumerate(zip(routes, labels)):
            if not r or not lab:
                placed.append(None)
                continue
            pts = r["pts"]
            segs = list(zip(pts, pts[1:]))
            others = [s for j, rr in enumerate(routes) if rr and j != i for s in zip(rr["pts"], rr["pts"][1:])]
            if r["kind"] == "loop":   # label just outside the loop, never on it
                (ax, ay), (bx, by) = pts[1], pts[2]
                bw, bh = lab["bw"], lab["bh"]
                side = r["ss"]
                box = {"top": Box((ax + bx) / 2 - bw / 2, ay - 8 - bh, bw, bh, None),
                       "bottom": Box((ax + bx) / 2 - bw / 2, ay + 8, bw, bh, None),
                       "right": Box(ax + 10, (ay + by) / 2 - bh / 2, bw, bh, None),
                       "left": Box(ax - 10 - bw, (ay + by) / 2 - bh / 2, bw, bh, None)}[side]
                bad = any(_overlap(box, b, 4) for b in obst) or any(_overlap(box, t, 6) for t in taken)
                taken.append(box)
                placed.append({"box": box, "seg": 1, "anchor": None, "hor": side in ("top", "bottom"),
                               "fit": 0, "bad": bad, "loop": side})
                continue
            best = None
            for k, (p, q) in enumerate(segs):
                hor = abs(p[1] - q[1]) < 0.5
                ln = abs(q[0] - p[0]) + abs(q[1] - p[1])
                dashed = self.edges[i]["async"]
                spots = [] if dashed and not lab["free"] else \
                    [(sp, False) for sp in self._label_spots(p, q, hor, lab, r["kind"].startswith("ch"))]
                if not lab["free"]:   # a bound label that can't sit on its line (or whose line is
                    # dashed — Excalidraw's export doesn't mask dashed lines) goes beside it
                    spots += [(sp, True) for sp in self._label_spots(p, q, hor, {**lab, "free": True}, False)]
                head = pts[-1]
                headbox = Box(head[0] - 16, head[1] - 16, 32, 32, None)
                for (box, anchor), beside in spots:
                    pen = anchor if isinstance(anchor, (int, float)) else 0
                    anchor = None if isinstance(anchor, (int, float)) else anchor
                    sp = self.spacing
                    fit = ln - (lab["bw"] + (64 if lab["free"] else 48) * sp if hor else lab["bh"] + 36 * sp)
                    hard = sum(1 for b in obst if _overlap(box, b, 4)) + sum(1 for t in taken if _overlap(box, t, 6)) \
                        + (1 if _overlap(box, headbox, 2) else 0)   # never over its own arrowhead
                    bad = 3 * hard   # on a box or another label: worst
                    own = [sg for j, sg in enumerate(segs) if j != k]   # its own other legs count too
                    bad += sum(1 for a, b in others + borders + own if self._seg_cross_box(a, b, box, pad=5))
                    if beside:
                        fit = ln - (lab["bw"] + 40 if hor else lab["bh"] + 30)
                    score = bad * 1000 + (0 if fit >= 0 else 300 - fit) - ln / 50 + (0 if hor else 20) + \
                        (0 if beside and dashed else 250 if beside else 0) + pen
                    if best is None or score < best[0]:
                        best = (score, k, box, anchor, hor, fit, beside, bad, hard)
            score, k, box, anchor, hor, fit, beside, nbad, nhard = best
            taken.append(box)
            # left of a vertical line: right-align so label and detail both hug the line
            align = "right" if not hor and box.right <= pts[k][0] else "left"
            placed.append({"box": box, "seg": k, "anchor": anchor, "hor": hor, "fit": fit, "bad": nbad > 0,
                           "hard": nhard > 0, "beside": beside, "align": align})
        return placed

    @staticmethod
    def _label_spots(p, q, hor, lab, channel):
        """Candidate label boxes on one segment: (box, anchor point on the line)."""
        bw, bh = lab["bw"], lab["bh"]
        out = []
        if not lab["free"]:   # bound: centered on the segment
            for t in (0.5, 0.3, 0.7):
                cx, cy = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
                w = lab["w"] + 2 * MASK_PAD
                out.append((Box(cx - max(w, lab["dw"]) / 2, cy - lab["h"] / 2, max(w, lab["dw"]),
                                 lab["h"] + (lab["dh"] + 6 if lab["detail"] else 0), None), (cx, cy)))
            return out
        # near the tail first, then centered, then near the head with room for the
        # arrowhead — in the direction the arrow runs (a leftward arrow ends on the left)
        if hor:
            x0, x1 = min(p[0], q[0]), max(p[0], q[0])
            tail, head = (x0 + 26, x1 - 44 - bw) if q[0] >= p[0] else (x1 - 26 - bw, x0 + 44)
            for x, pen in ((tail, 0), ((x0 + x1) / 2 - bw / 2, 4), (head, 12)):
                out.append((Box(x, p[1] - 8 - bh, bw, bh, None), pen))
                out.append((Box(x, p[1] + 10, bw, bh, None), pen + 2))
        else:
            y0, y1 = min(p[1], q[1]), max(p[1], q[1])
            tail, head = (y0 + 16, y1 - 40 - bh) if q[1] >= p[1] else (y1 - 16 - bh, y0 + 40)
            for y, pen in (((y0 + y1) / 2 - bh / 2, 0), (tail, 2), (head, 12)):
                out.append((Box(p[0] + 14, y, bw, bh, None), pen))
                out.append((Box(p[0] - 14 - bw, y, bw, bh, None), pen + 1))
        return out

    def _collisions(self, G, routes, placed, labels, cells, ncols, nrows) -> dict:
        """Which gaps to widen so every label fits its segment and touches nothing,
        and no two arrows run a few px apart (they read as one line)."""
        grow = {}

        def gap_at(v, bands):
            for i in range(len(bands) - 1):
                if bands[i][1] - 1 <= v <= bands[i + 1][0] + 1:
                    return i
            for i, (a0, a1) in enumerate(bands):   # inside a band: the nearer neighbouring gap
                if a0 <= v <= a1 and len(bands) > 1:
                    g = i - 1 if v - a0 < a1 - v else i
                    return min(max(g, 0), len(bands) - 2)
            return None
        segs = [(i, p, q) for i, r in enumerate(routes) if r for p, q in zip(r["pts"], r["pts"][1:])]
        for a in range(len(segs)):
            ia, p, q = segs[a]
            for ib, s0, s1 in segs[a + 1:]:
                if ia != ib and self._seg_x(p, q, s0, s1) == 4:
                    if abs(p[0] - q[0]) < 0.5:   # vertical pair: open the column gap they share
                        g = gap_at(p[0], G["cband"])
                        key = ("c", g) if g is not None else None
                    else:
                        g = gap_at(p[1], G["rband"])
                        key = ("r", g) if g is not None else None
                    if key:
                        grow[key] = max(grow.get(key, 0), 30)
        for i, pl in enumerate(placed):
            if not pl or (pl["fit"] >= 0 and not pl["bad"]):
                continue
            r = routes[i]
            p, q = r["pts"][pl["seg"]], r["pts"][pl["seg"] + 1]
            hor = pl["hor"]
            need = 40 if pl["fit"] >= 0 else min(400, -pl["fit"] + 10)
            if pl.get("loop"):
                g = gap_at(pl["box"].cy, G["rband"]) if hor else gap_at(pl["box"].cx, G["cband"])
                if g is not None:
                    key = ("r", g) if hor else ("c", g)
                    grow[key] = max(grow.get(key, 0), 40)
                continue
            if r["kind"] in ("ch-bottom", "ch-top") and hor or r["kind"] in ("ch-left", "ch-right") and not hor:
                grow[("ch", 0)] = max(grow.get(("ch", 0), 0), 24)
                continue
            if pl.get("hard") and pl["fit"] >= 0:   # fits, yet sits on a box/label: open both ways
                for axis, v, bands in (("c", pl["box"].cx, G["cband"]), ("r", pl["box"].cy, G["rband"])):
                    g = gap_at(v, bands)
                    if g is not None:
                        grow[(axis, g)] = max(grow.get((axis, g), 0), max(need, 40))
                continue
            # more room along the segment lets the label slide clear of what it touches;
            # a label squeezed onto a short jog asks for room on the route's longest run
            if pl["fit"] < 0 and not r["kind"].startswith("ch"):
                lab = labels[i]
                runs = [(abs(b_[0] - a_[0]) + abs(b_[1] - a_[1]), a_, b_) for a_, b_ in zip(r["pts"], r["pts"][1:])]
                hr = [t for t in runs if abs(t[1][1] - t[2][1]) < 0.5]
                ln, p, q = max(hr or runs)
                hor = abs(p[1] - q[1]) < 0.5
                need = max(40, (lab["bw"] + 64 if hor else lab["bh"] + 36) - ln + 10)
            if hor:
                g = gap_at((p[0] + q[0]) / 2, G["cband"])
                if g is None:
                    g = gap_at(pl["box"].cx, G["cband"])
                key = ("c", g) if g is not None else None
            else:
                g = gap_at((p[1] + q[1]) / 2, G["rband"])
                if g is None:
                    g = gap_at(pl["box"].cy, G["rband"])
                key = ("r", g) if g is not None else None
            if key:
                grow[key] = max(grow.get(key, 0), need)
        return grow

    def _parallel_runs(self, routes) -> int:
        segs = [(i, p, q) for i, r in enumerate(routes) if r for p, q in zip(r["pts"], r["pts"][1:])]
        n = 0
        for a in range(len(segs)):
            for ib, s0, s1 in segs[a + 1:]:
                if segs[a][0] != ib and self._seg_x(segs[a][1], segs[a][2], s0, s1) == 4:
                    n += 1
        return n

    def _place_outcomes(self, G, routes, placed) -> list:
        out = []
        allb = list(G["boxes"].values()) + [a["box"] for a in G["abox"]]
        ymax = max([b.bottom for b in allb] + [0])
        for o in self.outcomes:
            tw, th = text_size(o["text"], 18, HAND)
            dw, dh = text_size(o["detail"], 14, HAND) if o["detail"] else (0, 0)
            # under the return loop that reaches `near`, else under `near`
            loop = None
            for i, r in enumerate(routes):
                if r and r["kind"] == "ch-bottom" and (not o["near"] or o["near"] in
                                                                         (self.edges[i]["src"], self.edges[i]["dst"])):
                    loop = (r, placed[i])
            if loop:
                r, pl = loop
                y = max(p[1] for p in r["pts"]) + 18
                if pl and pl["box"].y > y - 30:   # label sits under the loop: go below it
                    y = pl["box"].bottom + 12
                xs = [p[0] for p in r["pts"]]
                x = pl["box"].x if pl else min(xs) + 24
            else:
                b = G["boxes"].get(o["near"]) if o["near"] else None
                x = b.x if b else 0
                y = ymax + 30
            out.append({**o, "box": Box(x, y, max(tw, dw), th + (dh + 6 if dh else 0), None), "th": th})
            ymax = max(ymax, y + th + dh + 10)
        return out

    def _grid_bounds(self, G) -> dict:
        xs, ys, xe, ye = [], [], [], []
        def add(b):
            xs.append(b.x); ys.append(b.y); xe.append(b.right); ye.append(b.bottom)
        for b in list(G["boxes"].values()) + list(G["zones"].values()):
            add(b)
        for a in G["abox"]:
            add(a["box"])
        for r in G["routes"]:
            if r:
                for p in r["pts"]:
                    add(Box(p[0], p[1], 0, 0, None))
        for pl in G["placed"]:
            if pl:
                add(pl["box"])
        for o in G["outcomes"]:
            add(o["box"])
        x0, y0 = min(xs + [0]), min(ys + [0])
        G["shift"] = (-x0, -y0)
        G["w"], G["h"] = max(xe + [0]) - x0, max(ye + [0]) - y0
        G["engine"] = "grid" if self._mode() == "grid" else "tiers"
        return G

    # ------------------------------------------------------------- grid render ----
    def _render_grid(self, d: Doc, G: dict, x: float, y: float, frame: bool):
        margin = 40
        section = self.style == "section"
        tsize = 36 if section else 28
        title_h = (text_size(self.title, tsize, HAND)[1] + 40) if (frame and self.title) else 0
        sx, sy = G["shift"]
        ox = x + (margin if frame else 0) + sx
        oy = y + (snap(margin + title_h) if frame else 0) + sy
        if frame:
            fw = snap(G["w"] + 2 * margin + 10)
            fh = snap(G["h"] + 2 * margin + title_h + 10)
            fw = max(fw, snap(text_size(self.title or "", tsize, HAND)[0] + 2 * margin + 20))
            d.frame(x, y, fw, fh, self.title, title_size=tsize, tone="warn" if section else None)
            total = Box(x, y, fw, fh, None)
        else:
            total = Box(x, y, G["w"], G["h"], None)

        def sh(b):
            return Box(b.x + ox, b.y + oy, b.w, b.h, None)
        routes = [None if r is None else {**r, "pts": [(p[0] + ox, p[1] + oy) for p in r["pts"]]}
                  for r in G["routes"]]
        segs = [(p, q) for r in routes if r for p, q in zip(r["pts"], r["pts"][1:])]
        lifted = []
        for zid in sorted(G["zones"], key=lambda z: len(self._zone_chain(z))):
            lifted += self._draw_zone(d, zid, sh(G["zones"][zid]), 0, 0, segs)
        bindto = dict(self._zone_el)
        for k, b in G["boxes"].items():
            bindto[k] = self._draw_item(d, k, sh(b), G["sizes"][k])
        for a in G["abox"]:
            self._draw_ann(d, a, sh(a["box"]))
        for i, (e, r) in enumerate(zip(self.edges, routes)):
            if r:
                pl = G["placed"][i]
                pl = pl and {**pl, "box": sh(pl["box"]),
                             "anchor": pl["anchor"] and (pl["anchor"][0] + ox, pl["anchor"][1] + oy)}
                self._draw_grid_edge(d, e, r, pl, G["labels"][i], bindto)
        for o in G["outcomes"]:
            b = sh(o["box"])
            d.text(b.x, b.y, o["text"], size=18, tone=o["tone"])
            if o["detail"]:
                d.text(b.x, b.y + o["th"] + 6, o["detail"], size=14, color=MUTED)
        for el in lifted:
            d.elements.remove(el)
            d.elements.append(el)
        return total

    def _draw_item(self, d: Doc, k: str, b: Box, m: dict) -> dict:
        """Draw one node of any kind; returns the element arrows bind to."""
        n = self.nodes[k]
        shape = m["shape"]
        start = len(d.elements)
        color = TONES.get(n["tone"], INK)
        if shape == "initial":
            bind = d.ellipse(b.x, b.y, b.w, b.h, color=INK, backgroundColor=INK)
        elif shape == "final":
            bind = d.ellipse(b.x, b.y, b.w, b.h, color=color)
            d.ellipse(b.x + 7, b.y + 7, b.w - 14, b.h - 14, color=color, backgroundColor=color)
        elif shape == "state":
            bind = d.rect(b.x, b.y, b.w, b.h, color="transparent", width=1, rounded=False,
                          customData={"hitbox": True})
            d.text(b.cx, b.y + 6, n["label"], size=STATE_SIZE, align="center", color=TONES.get(n["tone"], INK))
        elif shape == "image":
            bind = d.image(n["path"], b.x, b.y, b.w, b.h).el
        elif shape == "card":
            tone = TONES.get(n["tone"] or "blue", TONES["blue"])
            bind = d.rect(b.x, b.y, b.w, b.h, color=tone, width=1)
            d.text(b.x + 16, b.y + 14, n["label"], size=16, color=tone, font=SANS)
            if n["icon"]:
                self._icon(d, n["icon"], b.right - 40, b.y + 9, 26)
            d.line((b.x, b.y + 44), (b.right, b.y + 44), color=tone, width=1, dashed=True)
            yy = b.y + 44 + 30
            if n.get("button"):
                bw = m["bw"]
                d.rect(b.cx - bw / 2, yy, bw, 50, width=2)
                d.text(b.cx, yy + 13, n["button"], size=16, align="center")
                yy += 50 + 30
            if n.get("body"):
                d.text(b.x + 20, yy, n["body"], size=12, font=MONO)
                yy += m["bodh"] + 24
            if n.get("caption"):
                d.text(b.x + 30, b.bottom - m["ch"] - 24, n["caption"], size=16)
        else:
            return self._draw_node(d, k, b, m, None, 0, 0)
        group(d.elements[start:])
        return bind

    @staticmethod
    def _badge(d, cx, y, badge, bw, bh):
        """Small status pill ("Paid", "Success") in its tone."""
        text, tone = (badge[0], badge[1] if len(badge) > 1 else "ok")
        c = TONES.get(tone, INK)
        d.rect(cx - bw / 2, y, bw, bh, color=c, width=2)
        d.text(cx, y + (bh - text_size(text, 18, HAND)[1]) / 2, text, size=18, align="center", color=c)

    def _icon(self, d, ref, x, y, size):
        i0 = len(d.elements)
        try:
            if icons is not None and icons.exists(ref):
                icons.draw(d, ref, x, y, size)
                return True
            if ref and not str(ref).count(":"):
                d.logo(ref, x, y, size=size)
                return True
        except Exception:
            del d.elements[i0:]
        return False

    def _draw_ann(self, d: Doc, a: dict, b: Box):
        start = len(d.elements)
        tone = a.get("tone")
        if a["kind"] == "record":
            t = d.text(b.x, b.y, a["title"], size=REC_SIZE, tone=tone)
            if a["fields"]:
                d.text(b.x, b.y + t["height"] + 4, a["fields"], size=REC_MONO, font=MONO)
        elif a["kind"] == "steps":
            yy = b.y
            for j, (txt, det, tn) in enumerate(a["items"]):
                t = d.text(b.x, yy, f"{a['start'] + j}  {txt}", size=REC_SIZE, tone=tn)
                yy += t["height"]
                if det:
                    dt = d.text(b.x + 22, yy + 2, det, size=REC_MONO, font=MONO,
                                color=MUTED if tn is None else TONES.get(tn, INK))
                    yy += dt["height"] + 2
                yy += 12
        elif a["kind"] == "caption":
            d.text(b.x, b.y, a["text"], size=16)
        else:
            d.text(b.x, b.y, a["text"], size=REC_MONO if a.get("mono") else NOTE_SIZE,
                   font=MONO if a.get("mono") else HAND, color=TONES.get(tone, MUTED) if tone else INK)
        if len(d.elements) - start > 1:
            group(d.elements[start:])

    def _draw_grid_edge(self, d, e, r, pl, lab, bindto):
        color = TONES.get(e["tone"], INK)
        pts = self._simplify(r["pts"])
        if len(pts) < 2:
            return
        pts = self._trim(pts, GAP, GAP)
        bound = lab is not None and not lab["free"] and r["kind"] != "loop" and not (pl or {}).get("beside")
        if bound and pl:
            pts = self._center_label_on(pts, pl["anchor"] or (pl["box"].cx, pl["box"].cy))
        arr = d.arrow(*pts, color=color, dashed=e["async"], curved=False)
        arr["roundness"] = None
        bind_arrow(arr, bindto.get(e["src"]), bindto.get(e["dst"]))
        for key in ("startBinding", "endBinding"):
            if arr.get(key):
                arr[key]["gap"] = GAP
        if self.elbowed:
            self._make_elbow(arr, pts, e, bindto)
        if not lab or not pl:
            return
        parts = []
        if bound:
            ax, ay = self.label_anchor(pts)
            tw, th = lab["w"] + 2 * MASK_PAD, lab["h"]
            t = d._base("text", ax - tw / 2, ay - th / 2, tw, th, strokeColor=color, text=lab["text"],
                        originalText=lab["text"], fontSize=EDGE_SIZE, fontFamily=HAND, textAlign="center",
                        verticalAlign="middle", containerId=arr["id"], autoResize=True, lineHeight=1.25,
                        strokeWidth=1)
            arr["boundElements"] = (arr.get("boundElements") or []) + [{"type": "text", "id": t["id"]}]
            parts.append(t)
            if lab["detail"]:
                dx, dy = ax - lab["dw"] / 2, ay + lab["h"] / 2 + 6
                k = len(pts) // 2 - 1
                if abs(pts[k][0] - pts[k + 1][0]) < 0.5:
                    parts.append(d.rect(dx - 4, dy - 2, lab["dw"] + 8, lab["dh"] + 4, color="transparent",
                                        fill="#ffffff", width=1, rounded=False, customData={"mask": True}))
                dt = d.text(dx, dy, lab["detail"], size=DETAIL_SIZE, font=MONO, color=MUTED)
                if len(parts) > 1:
                    dt["customData"] = {"masked": True}
                parts.append(dt)
        else:
            b = pl["box"]
            right = pl.get("align") == "right"
            parts.append(d.text(b.right if right else b.x, b.y, lab["text"], size=EDGE_SIZE, tone=e["tone"],
                                align="right" if right else "left"))
            if lab["detail"]:
                parts.append(d.text(b.right if right else b.x, b.y + lab["h"] + 4, lab["detail"], size=DETAIL_SIZE,
                                    font=MONO, color=MUTED, align="right" if right else "left"))
        group([arr] + parts)

    def _make_elbow(self, arr, pts, e, bindto):
        arr["elbowed"] = True
        arr["fixedSegments"] = None
        arr["startIsSpecial"] = None
        arr["endIsSpecial"] = None
        for key, p in (("startBinding", pts[0]), ("endBinding", pts[-1])):
            b, el = arr.get(key), bindto.get(e["src"] if key == "startBinding" else e["dst"])
            if b and el:
                b["fixedPoint"] = [round(min(1.0, max(0.0, (p[0] - el["x"]) / el["width"])), 4),
                                   round(min(1.0, max(0.0, (p[1] - el["y"]) / el["height"])), 4)]

    # ---------------------------------------------------------------- render ----
    def render(self, doc: Doc | None = None, x: float = 0, y: float = 0, frame: bool = True):
        """Draw the diagram. Without doc → a new Doc (returned). With doc → drawn
        into it with the top-left at (x, y); returns the Box of the whole thing.
        Prints check() first, one "check: …" line each ("check: clean" if none)."""
        for line in self.check() or ["clean"]:
            print(f"check: {line}")
        with self._view():
            return self._render_view(doc, x, y, frame)

    def _render_view(self, doc, x, y, frame):
        own = doc is None
        d = doc or Doc()
        self._zone_el = {}
        L = self.layout()
        if L.get("engine") in ("grid", "tiers"):
            total = self._render_grid(d, L, x, y, frame)
            return d if own else total
        margin = 40
        title_h = 0
        section = self.style == "section"
        tsize = 36 if section else 28
        if frame and self.title:
            title_h = text_size(self.title, tsize, HAND)[1] + 40
        ox, oy = x + (margin if frame else 0), y + (snap(margin + title_h) if frame else 0)
        if frame:
            fw = snap(L["w"] + 2 * margin + 10)
            fh = snap(L["h"] + 2 * margin + title_h + 10)
            fw = max(fw, snap(text_size(self.title or "", tsize, HAND)[0] + 2 * margin + 20))
            d.frame(x, y, fw, fh, self.title, title_size=tsize, tone="warn" if section else None)
            total = Box(x, y, fw, fh, None)
        else:
            total = Box(x, y, L["w"], L["h"], None)
        # zones (outermost first so inner ones sit on top)
        segs = [((p[0] + ox, p[1] + oy), (q[0] + ox, q[1] + oy))
                for ed in L["edges"] if ed for p, q in zip(ed["points"], ed["points"][1:])]
        lifted = []
        for zid in sorted(L["zones"], key=lambda z: len(self._zone_chain(z))):
            lifted += self._draw_zone(d, zid, L["zones"][zid], ox, oy, segs)
        bindto = dict(self._zone_el)
        for nid, b in L["nodes"].items():
            m = L["sizes"][nid]
            bb = Box(b.x + ox, b.y + oy, b.w, b.h, None)
            bindto[nid] = (self._draw_node(d, nid, bb, m, L["notes"].get(nid), ox, oy)
                           if m["shape"] in ("box", "cylinder", "queue") else self._draw_item(d, nid, bb, m))
        for e, ed, lab in zip(self.edges, L["edges"], L["labels"]):
            if ed and ed["points"]:
                self._draw_edge(d, e, ed, lab, bindto, ox, oy)
        for el in lifted:            # zone labels render above any arrow that dips under them
            d.elements.remove(el)
            d.elements.append(el)
        return d if own else total

    def _draw_zone(self, d, zid, b, ox, oy, segs):
        z = self.zones[zid]
        color = TONES.get(z["tone"], MUTED)
        start = len(d.elements)
        x, y = b.x + ox, b.y + oy
        rect = d.rect(x, y, b.w, b.h, color=color, width=1, dashed=True)
        if not hasattr(self, "_zone_el"):
            self._zone_el = {}
        self._zone_el[zid] = rect   # edges may end on a zone: they bind to its outline
        lw, lh = text_size(z["label"], ZONE_SIZE, HAND)
        # slide the label along the top band until no edge crosses it; if every
        # spot is crossed, keep it top-left on a white mask (the edge dips under it)
        spots = [(x + 16 + k * 20, y + 12) for k in range(max(1, int((b.w - lw - 32) // 20) + 1))]
        free = [sp for sp in spots
                if not any(_seg_hits(p, q, (sp[0] - 6, sp[1] - 4, sp[0] + lw + 6, sp[1] + lh + 4))
                           for p, q in segs)]
        lx, ly = (free or spots)[0]
        if not free:
            m = d.rect(lx - 6, ly - 2, lw + 12, lh + 4, color="transparent", fill="#ffffff", width=1,
                       rounded=False, customData={"mask": True})
        t = d.text(lx, ly, z["label"], size=ZONE_SIZE, color=color)
        if not free:
            t["customData"] = {"masked": True}
        group(d.elements[start:])
        return d.elements[start + 1:]   # label (+ mask): lifted above the arrows later

    def _draw_node(self, d, nid, b, m, note_xy, ox, oy) -> dict:
        n = self.nodes[nid]
        color = TONES.get(n["tone"], INK)
        start = len(d.elements)
        if m["shape"] == "cylinder":
            bind, _ = d.cylinder(b.x, b.y, b.w, b.h, color=color, cap=CAP)
            top, bottom = b.y + CAP, b.bottom - CAP / 2
            left, right = b.x, b.right
        elif m["shape"] == "queue":
            bind = d.rect(b.x, b.y, b.w, b.h, color=color, rounded=False)
            for i in (1, 2, 3):
                xx = b.right - i * 14
                d.line((xx, b.y), (xx, b.bottom), color=color, width=1)
            top, bottom, left, right = b.y, b.bottom, b.x, b.right - SLOTS
        else:
            bind = d.rect(b.x, b.y, b.w, b.h, color=color)
            if n["kind"] == "final":   # terminal state: double border
                d.rect(b.x + 6, b.y + 6, b.w - 12, b.h - 12, color=color, width=1)
            top, bottom, left, right = b.y, b.bottom, b.x, b.right
        badge = m.get("badge")
        if m.get("flow"):   # composed-flow box: logo on top, centered label, status pill
            yy = top + (bottom - top - m["content_h"]) / 2
            if m["icon"] and self._icon(d, m["icon"], b.cx - FLOW_ICON / 2, yy, FLOW_ICON):
                yy += FLOW_ICON + 10
            d.text(b.cx, yy, n["label"], size=LABEL_SIZE, align="center", color=color)
            yy += m["lh"]
            if m["tech"]:
                d.text(b.cx, yy + 4, m["tech"], size=TECH_SIZE, font=MONO, align="center", color=MUTED)
                yy += m["th"] + 4
            if badge:
                self._badge(d, b.cx, yy + 14, badge, m["bw"], m["bh"])
            group(d.elements[start:])
            return bind
        # icon + text block, centered as one unit in the content area
        if badge:
            bottom -= m["bh"] + 10
        cx0 = left + (right - left - m["content_w"]) / 2
        cy = (top + bottom) / 2
        tx = cx0
        if m["icon"]:
            i0 = len(d.elements)
            try:
                icons.draw(d, m["icon"], cx0, cy - ICON / 2, ICON)
                tx = cx0 + ICON + ICON_GAP
            except Exception:
                del d.elements[i0:]
                tx = left + (right - left - m["text_w"]) / 2
        ty = cy - m["text_h"] / 2
        if badge:
            self._badge(d, (left + right) / 2, bottom + 4, badge, m["bw"], m["bh"])
        align_center = not m["icon"]
        if align_center:
            d.text((left + right) / 2, ty, n["label"], size=LABEL_SIZE, align="center",
                   color=TONES.get(n["tone"], INK))
            if m["tech"]:
                d.text((left + right) / 2, ty + m["lh"] + 4, m["tech"], size=TECH_SIZE, font=MONO,
                       align="center", color=MUTED)
        else:
            d.text(tx, ty, n["label"], size=LABEL_SIZE, color=TONES.get(n["tone"], INK))
            if m["tech"]:
                d.text(tx, ty + m["lh"] + 4, m["tech"], size=TECH_SIZE, font=MONO, color=MUTED)
        if m["note"] and note_xy:
            nw, nh = m["note_wh"]
            horiz = self._dir in ("right", "left")
            nx, ny = note_xy[0] + ox, note_xy[1] + oy
            if horiz:   # center under the box regardless of ELK's label x
                nx = b.cx - nw / 2
            d.text(nx, ny, m["note"], size=NOTE_SIZE, color=MUTED,
                   align="left")
        group(d.elements[start:])
        return bind

    # ---- edges ----
    @staticmethod
    def _simplify(pts):
        out = []
        for p in pts:
            if out and abs(out[-1][0] - p[0]) < 0.5 and abs(out[-1][1] - p[1]) < 0.5:
                continue
            out.append(p)
        i = 1
        while i < len(out) - 1:   # drop collinear interior points
            a, b, c = out[i - 1], out[i], out[i + 1]
            if (abs(a[0] - b[0]) < 0.5 and abs(b[0] - c[0]) < 0.5) or (abs(a[1] - b[1]) < 0.5 and abs(b[1] - c[1]) < 0.5):
                out.pop(i)
            else:
                i += 1
        return out

    @staticmethod
    def _trim(pts, g_start, g_end):
        """Pull the arrow ends back from the shapes by the binding gap."""
        def pull(p, q, g):
            dx, dy = q[0] - p[0], q[1] - p[1]
            ln = math.hypot(dx, dy)
            if ln <= 2 * g:
                return p
            return (p[0] + dx / ln * g, p[1] + dy / ln * g)
        pts = list(pts)
        pts[0] = pull(pts[0], pts[1], g_start)
        pts[-1] = pull(pts[-1], pts[-2], g_end)
        return pts

    @staticmethod
    def label_anchor(pts):
        """Where Excalidraw 0.18 centers a label bound to an arrow with these
        (absolute) points: odd count → the middle point; even → the middle of the
        middle segment (straight segments, roundness null)."""
        n = len(pts)
        if n % 2 == 1:
            return pts[n // 2]
        a, b = pts[n // 2 - 1], pts[n // 2]
        return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

    @staticmethod
    def _center_label_on(pts, c):
        """Insert collinear points so that Excalidraw's label anchor (midpoint of
        the middle segment) lands exactly on c (projected onto the path)."""
        best = None
        for k in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[k], pts[k + 1]
            dx, dy = x2 - x1, y2 - y1
            ln2 = dx * dx + dy * dy
            if ln2 == 0:
                continue
            t = max(0.0, min(1.0, ((c[0] - x1) * dx + (c[1] - y1) * dy) / ln2))
            p = (x1 + t * dx, y1 + t * dy)
            dist = math.hypot(p[0] - c[0], p[1] - c[1])
            if best is None or dist < best[0] - 1e-6:
                best = (dist, k, t, math.sqrt(ln2))
        if best is None:
            return pts
        _, k, t, ln = best
        # keep the anchor at least 4px inside the segment
        t = min(max(t, 4 / ln if ln > 8 else 0.5), 1 - (4 / ln if ln > 8 else 0.5))
        (x1, y1), (x2, y2) = pts[k], pts[k + 1]
        ux, uy = (x2 - x1) / ln, (y2 - y1) / ln
        d = min(t * ln, (1 - t) * ln) / 2
        cx, cy = x1 + t * (x2 - x1), y1 + t * (y2 - y1)
        A, B = (cx - ux * d, cy - uy * d), (cx + ux * d, cy + uy * d)
        before, after = list(pts[:k + 1]) + [A], [B] + list(pts[k + 1:])

        def split_longest(seq, protect_last):
            # seq is a polyline; insert the midpoint of its longest segment
            segs = range(len(seq) - 1)
            j = max(segs, key=lambda i: math.hypot(seq[i + 1][0] - seq[i][0], seq[i + 1][1] - seq[i][1]))
            m = ((seq[j][0] + seq[j + 1][0]) / 2, (seq[j][1] + seq[j + 1][1]) / 2)
            seq.insert(j + 1, m)
        while len(before) < len(after):
            split_longest(before, True)
        while len(after) < len(before):
            split_longest(after, False)
        return before + after

    def _draw_edge(self, d, e, ed, lab, bindto, ox, oy):
        color = TONES.get(e["tone"], INK)
        pts = [(p[0] + ox, p[1] + oy) for p in ed["points"]]
        if ed.get("loop"):   # self-transition: loop over the box, label above it
            arr = d.arrow(*pts, color=color, dashed=e["async"], curved=False)
            bind_arrow(arr, bindto.get(e["src"]), bindto.get(e["dst"]))
            parts = []
            if lab:
                parts.append(d.text((pts[1][0] + pts[2][0]) / 2, pts[1][1] - 8 - lab["h"], lab["text"],
                                    size=EDGE_SIZE, align="center", color=color))
            group([arr] + parts)
            return
        pts = self._simplify(pts)
        if len(pts) < 2:
            return
        pts = self._trim(pts, GAP, GAP)
        if lab:
            c = ed["label_center"]
            c = (c[0] + ox, c[1] + oy) if c else None
            if c is None:   # fallback layout: middle of the longest segment
                k = max(range(len(pts) - 1),
                        key=lambda i: math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]))
                c = ((pts[k][0] + pts[k + 1][0]) / 2, (pts[k][1] + pts[k + 1][1]) / 2)
            pts = self._center_label_on(pts, c)
        arr = d.arrow(*pts, color=color, dashed=e["async"], curved=False)
        arr["roundness"] = None
        bind_arrow(arr, bindto.get(e["src"]), bindto.get(e["dst"]))
        for key in ("startBinding", "endBinding"):
            if arr.get(key):
                arr[key]["gap"] = GAP
        if self.elbowed:
            # elbow arrows keep their bindings through Excalidraw's import only with a
            # fixedPoint (0..1 ratios on the shape); the editor then re-routes them
            # orthogonally whenever a bound box moves
            arr["elbowed"] = True
            arr["fixedSegments"] = None
            arr["startIsSpecial"] = None
            arr["endIsSpecial"] = None
            for key, p in (("startBinding", pts[0]), ("endBinding", pts[-1])):
                b, el = arr.get(key), bindto.get(e["src"] if key == "startBinding" else e["dst"])
                if b and el:
                    b["fixedPoint"] = [round(min(1.0, max(0.0, (p[0] - el["x"]) / el["width"])), 4),
                                       round(min(1.0, max(0.0, (p[1] - el["y"]) / el["height"])), 4)]
        if not lab:
            return
        ax, ay = self.label_anchor(pts)
        tw, th = lab["w"] + 2 * MASK_PAD, lab["h"]
        t = d._base("text", ax - tw / 2, ay - th / 2, tw, th,
                    strokeColor=color, text=lab["text"], originalText=lab["text"],
                    fontSize=EDGE_SIZE, fontFamily=HAND, textAlign="center", verticalAlign="middle",
                    containerId=arr["id"], autoResize=True, lineHeight=1.25, strokeWidth=1)
        arr["boundElements"] = (arr.get("boundElements") or []) + [{"type": "text", "id": t["id"]}]
        if e["async"]:   # Excalidraw's export doesn't mask dashed lines under a label: a white patch does
            m = d.rect(ax - tw / 2, ay - th / 2 - 2, tw, th + 4, color="transparent", fill="#ffffff", width=1,
                       rounded=False, customData={"mask": True})
            d.elements.remove(m)
            d.elements.insert(d.elements.index(t), m)
            t["customData"] = {"masked": True}
            group([arr, m, t])
        if lab["detail"]:
            dx, dy = ax - lab["dw"] / 2, ay + lab["h"] / 2 + 6
            k = len(pts) // 2 - 1
            vertical = abs(pts[k][0] - pts[k + 1][0]) < 0.5
            parts = []
            if vertical:   # the line keeps going under the detail: mask it
                parts.append(d.rect(dx - 4, dy - 2, lab["dw"] + 8, lab["dh"] + 4, color="transparent",
                                    fill="#ffffff", width=1, rounded=False, customData={"mask": True}))
            dt = d.text(dx, dy, lab["detail"], size=DETAIL_SIZE, font=MONO, color=MUTED)
            if vertical:
                dt["customData"] = {"masked": True}
            parts.append(dt)
            group([arr, t] + parts)


__all__ = ["System"]
