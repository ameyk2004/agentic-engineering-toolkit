"""Tests for the system-design DSL (scripts/system.py) and the excal.py pieces it
relies on. Stdlib only. Run: python3 tests/test_system.py

ELK-dependent tests are skipped (not failed) when node / the ELK bundle are
missing; the pure-Python fallback is tested either way."""
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import excal  # noqa: E402
import system  # noqa: E402
from excal import Doc, Library, Sequence, text_size  # noqa: E402
from render import lint  # noqa: E402
from system import System  # noqa: E402

HAVE_ELK = system.have_elk()


class Skip(Exception):
    pass


def need_elk():
    if not HAVE_ELK:
        raise Skip("ELK not available (run scripts/setup.sh)")


# ------------------------------------------------------------------ samples ----
def url_shortener(level=3, direction="right"):
    s = System("URL shortener — create & redirect", direction=direction, level=level)
    s.zone("edge", "Edge")
    s.zone("vpc", "VPC · us-east-1")
    s.zone("data", "Data tier", parent="vpc")
    s.zone("analytics", "Click analytics (async)", parent="vpc")
    s.node("users", "Clients", kind="users", tech="browser · mobile")
    s.node("cdn", "CDN", kind="cdn", zone="edge", tech="CloudFront", note="caches 302s 60s")
    s.node("lb", "Load balancer", kind="lb", zone="vpc", tech="ALB · L7")
    s.node("api", "URL API", kind="service", zone="vpc", tech="Go · 6 pods", note="stateless")
    s.node("kgs", "Key-gen", kind="service", zone="vpc", tech="Go", note="pre-allocated base62 ranges")
    s.node("cache", "Cache", kind="cache", zone="data", tech="Redis", note="url:{code} TTL 24h")
    s.node("db", "urls primary", kind="db", zone="data", tech="Postgres", note="PK short_code")
    s.node("replica", "Read replicas", kind="db", zone="data", tech="Postgres ×3")
    s.node("q", "click-events", kind="queue", zone="analytics", tech="Kafka")
    s.node("consumer", "Click consumer", kind="worker", zone="analytics", tech="Go")
    s.node("olap", "Click store", kind="db", zone="analytics", tech="ClickHouse")
    s.edge("users", "lb", "POST /api/urls", step="W1")
    s.edge("lb", "api", "route /api, /{code}", step="W2·R3")
    s.edge("api", "kgs", "next code range", step="W3")
    s.edge("api", "db", "INSERT urls", tone="ok", detail="(code, long_url, owner)", step="W4")
    s.edge("users", "cdn", "GET /{code}", step="R1")
    s.edge("cdn", "lb", "MISS → origin", step="R2")
    s.edge("api", "cache", "GET url:{code}", step="R4")
    s.edge("api", "replica", "SELECT on miss", step="R5")
    s.edge("api", "q", "publish click", async_=True, step="R6")
    s.edge("db", "replica", "WAL stream", async_=True, step=False, tone="muted")
    s.edge("q", "consumer", "consume", async_=True, step=False)
    s.edge("consumer", "olap", "batch INSERT clicks", async_=True, step=False)
    return s


def chat(level=3, direction="down"):
    s = System("Chat — how Alice's message reaches Bob", direction=direction, level=level)
    s.zone("region", "Backend · one region")
    s.zone("vendors", "Apple / Google")
    s.node("alice", "Alice's phone", kind="mobile", tech="iOS app")
    s.node("media", "Media service", kind="service", zone="region", tech="Go", note="presigned PUT URLs")
    s.node("gwa", "Gateway gw-3", kind="gateway", zone="region", tech="WebSocket · Envoy")
    s.node("chat", "Chat service", kind="service", zone="region", tech="Go · gRPC")
    s.node("bucket", "media", kind="bucket", zone="region", tech="S3")
    s.node("msgs", "messages", kind="db", zone="region", tech="Cassandra", note="PK chat_id · CK ts")
    s.node("kafka", "msgs.deliver", kind="topic", zone="region", tech="Kafka")
    s.node("worker", "Delivery worker", kind="worker", zone="region", tech="Go")
    s.node("presence", "presence", kind="cache", zone="region", tech="Redis", note="TTL 60s")
    s.node("gwb", "Gateway gw-7", kind="gateway", zone="region", tech="WebSocket · Envoy")
    s.node("push", "Push service", kind="service", zone="region", tech="Go")
    s.node("apns", "APNs / FCM", kind="cloud", zone="vendors", tech="HTTP/2", tone="blue")
    s.node("bob", "Bob's phone", kind="mobile", tech="Android app")
    s.edge("alice", "media", "POST /media/upload-url")
    s.edge("alice", "bucket", "PUT object (presigned)")
    s.edge("alice", "gwa", "WS SEND m1")
    s.edge("gwa", "chat", "gRPC Send")
    s.edge("chat", "msgs", "INSERT message", tone="ok")
    s.edge("chat", "kafka", "publish m1", async_=True)
    s.edge("kafka", "worker", "consume", async_=True)
    s.edge("worker", "presence", "GET presence:bob")
    s.edge("worker", "gwb", "route m1 (online)")
    s.edge("gwb", "bob", "WS DELIVER m1", tone="ok")
    s.edge("worker", "push", "bob offline", async_=True, tone="warn")
    s.edge("push", "apns", "send notification", tone="blue")
    s.edge("apns", "bob", "push", tone="blue")
    return s


def thumbnails(level=3, direction="right"):
    s = System("Image thumbnails", direction=direction, level=level)
    s.node("web", "Web app", kind="browser", tech="React")
    s.node("api", "Upload API", kind="api", tech="Node · Express")
    s.node("s3", "originals", kind="bucket", tech="S3", note="ObjectCreated → SQS")
    s.node("q", "resize-jobs", kind="queue", tech="SQS")
    s.node("fn", "Resizer", kind="function", tech="Lambda · sharp")
    s.edge("web", "api", "POST /uploads")
    s.edge("api", "s3", "PutObject")
    s.edge("s3", "q", "ObjectCreated event", async_=True)
    s.edge("q", "fn", "batch of 10", async_=True)
    s.edge("fn", "s3", "PutObject thumbs/", tone="ok")
    return s


SAMPLES = (url_shortener, chat, thumbnails)


# ------------------------------------------------------------------ helpers ----
def is_icon(e):
    return bool((e.get("customData") or {}).get("icon"))   # drawn icon internals


def integrity(data):
    """Binding / containment problems Excalidraw would trip over ([] = sound)."""
    els = {e["id"]: e for e in data["elements"]}
    probs = []
    for e in data["elements"]:
        if e["type"] == "arrow" and not is_icon(e):
            for k in ("startBinding", "endBinding"):
                b = e.get(k)
                if not b:
                    probs.append(f"arrow {e['id']} has no {k}")
                    continue
                t = els.get(b["elementId"])
                if t is None:
                    probs.append(f"arrow {e['id']} {k} → missing {b['elementId']}")
                    continue
                if t["type"] not in excal.BINDABLE:
                    probs.append(f"arrow {e['id']} bound to non-bindable {t['type']}")
                if e["id"] not in [x["id"] for x in (t.get("boundElements") or [])]:
                    probs.append(f"{t['type']} {t['id']} does not list arrow {e['id']}")
                if not (4 <= b["gap"] <= 8) or not -1 <= b["focus"] <= 1:
                    probs.append(f"arrow {e['id']} {k} gap/focus out of range: {b}")
            for be in e.get("boundElements") or []:
                t = els.get(be["id"])
                if t is None or t.get("containerId") != e["id"]:
                    probs.append(f"arrow {e['id']} lists {be['id']} which is not its bound text")
        if e["type"] == "text" and e.get("containerId"):
            c = els.get(e["containerId"])
            if c is None or e["id"] not in [x["id"] for x in (c.get("boundElements") or [])]:
                probs.append(f"text {e['text']!r} containerId not mirrored")
        for be in e.get("boundElements") or []:
            if be["id"] not in els:
                probs.append(f"{e['type']} {e['id']} lists missing {be['id']}")
    return probs


def abs_points(a):
    return [(a["x"] + px, a["y"] + py) for px, py in a["points"]]


def arrows(data):
    return [e for e in data["elements"] if e["type"] == "arrow" and not is_icon(e)]


def node_boxes(s, L):
    return list(L["nodes"].values())


def overlaps(a, b, pad=0):
    return not (a.right + pad <= b.x or b.right + pad <= a.x or a.bottom + pad <= b.y or b.bottom + pad <= a.y)


# -------------------------------------------------------------------- check ----
def test_samples_check_clean():
    for f in SAMPLES:
        assert f().check() == [], (f.__name__, f().check())


def test_check_errors():
    s = System("x")
    s.zone("z", "Zone", parent="nope")
    s.node("a", "A", tech="Go")
    s.node("a", "A again", tech="Go")
    s.node("b", "B", zone="ghost", tech="Go")
    s.edge("a", "b")                       # no label: a WARN (structural links are fine)
    s.edge("a", "missing", "GET /x")       # unknown node
    s.edge("a", "z", "GET /y")             # an edge may end on a zone
    out = s.check()
    text = "\n".join(p for p in out if p.startswith("ERROR"))
    assert "duplicate id 'a'" in text, text
    assert "unknown parent zone 'nope'" in text, text
    assert "unknown zone 'ghost'" in text, text
    assert "unknown node 'missing'" in text, text
    assert "a→z" not in text, text
    assert any(p.startswith("WARN") and "no label" in p for p in out), out


def test_check_warnings():
    s = System("x", level=3)
    s.node("hub", "Hub", kind="service")           # no tech at L3
    for i in range(16):
        s.node(f"n{i}", f"N{i}", kind="client")
    for i in range(5):
        s.edge(f"n{i}", "hub", "calls" if i == 0 else f"GET /v{i}")
    s.edge("n5", "n6", "POST /a/very/long/path/that/keeps/going?with=query&and=more")
    warns = "\n".join(p for p in s.check() if p.startswith("WARN"))
    assert "vague label 'calls'" in warns, warns
    assert "split by C4 level/phase" in warns, warns
    assert "'hub' has 5 incoming" in warns, warns
    assert "'n15' is isolated" in warns, warns
    assert "chars — keep ≤40" in warns, warns
    assert "'hub' (service) has no tech=" in warns, warns
    assert all("no tech=" not in p for p in System("x", level=2).node("a", "A", kind="db").check())


def test_numbering_and_explicit_steps():
    s = System("x")
    s.node("a", "A", tech="Go"); s.node("b", "B", tech="Go"); s.node("c", "C", tech="Go")
    s.edge("a", "b", "GET /one")
    s.edge("b", "c", "GET /two", step="R7")
    s.edge("c", "a", "GET /three", step=False)
    s.edge("a", "c", "GET /four")
    texts = [s._edge_text(e, n) for e, n in zip(s.edges, s._numbers())]
    assert texts == ["1  GET /one", "R7  GET /two", "GET /three", "2  GET /four"], texts
    s.numbered = False
    assert [s._edge_text(e, n) for e, n in zip(s.edges, s._numbers())][0] == "GET /one"


def test_levels_control_detail():
    def texts(level):
        d = url_shortener(level).render()
        return {e["text"] for e in d.elements if e["type"] == "text"}
    l1, l2, l3, l4 = texts(1), texts(2), texts(3), texts(4)
    assert "Go · 6 pods" not in l1 and "stateless" not in l1
    assert "Go · 6 pods" in l2 and "stateless" not in l2
    assert "Go · 6 pods" in l3 and "stateless" in l3 and "(code, long_url, owner)" not in l3
    assert "(code, long_url, owner)" in l4


# ------------------------------------------------------------ ELK renders ----
def test_bindings_integrity():
    need_elk()
    for f in SAMPLES:
        data = f().render().to_dict()
        assert integrity(data) == [], (f.__name__, integrity(data)[:5])
        assert len(arrows(data)) == len(f().edges)


def test_label_sits_where_excalidraw_puts_it():
    """Excalidraw 0.18 centers an arrow's bound text on the middle point (odd
    count) or the middle of the middle segment (even count)."""
    need_elk()
    for f in SAMPLES:
        data = f().render().to_dict()
        els = {e["id"]: e for e in data["elements"]}
        n = 0
        for a in arrows(data):
            for be in a.get("boundElements") or []:
                t = els[be["id"]]
                ax, ay = System.label_anchor(abs_points(a))
                cx, cy = t["x"] + t["width"] / 2, t["y"] + t["height"] / 2
                assert abs(ax - cx) < 0.6 and abs(ay - cy) < 0.6, (f.__name__, t["text"], (ax, ay), (cx, cy))
                assert len(a["points"]) % 2 == 0, "even point count → label on a segment, not a corner"
                n += 1
        assert n == len(f().edges)


def test_routes_are_orthogonal_and_sharp():
    need_elk()
    for f in SAMPLES:
        for a in arrows(f().render().to_dict()):
            assert a["roundness"] is None
            pts = a["points"]
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                assert abs(x1 - x2) < 0.01 or abs(y1 - y2) < 0.01, (f.__name__, pts)


def test_samples_lint_clean():
    need_elk()
    for f in SAMPLES:
        for direction in ("right", "down"):
            issues = lint(f(direction=direction).render().to_dict())
            assert issues == [], (f.__name__, direction, issues[:6])


def test_nodes_and_zones_do_not_overlap():
    need_elk()
    for f in SAMPLES:
        s = f()
        L = s.layout()
        boxes = list(L["nodes"].items())
        for i, (ka, a) in enumerate(boxes):
            for kb, b in boxes[i + 1:]:
                assert not overlaps(a, b), (f.__name__, ka, kb)
        for zid, zb in L["zones"].items():
            for k, b in L["nodes"].items():
                member = zid in s._zone_chain(s.nodes[k]["zone"])
                inside = zb.x <= b.x and zb.y <= b.y and b.right <= zb.right and b.bottom <= zb.bottom
                assert inside == member or (not member and not overlaps(zb, b)), (f.__name__, zid, k)


def test_nodes_are_grouped_and_bound_to_one_shape():
    need_elk()
    data = url_shortener().render().to_dict()
    els = {e["id"]: e for e in data["elements"]}
    targets = {a[k]["elementId"] for a in arrows(data) for k in ("startBinding", "endBinding")}
    for tid in targets:
        t = els[tid]
        assert t["type"] == "rectangle" and t["groupIds"], t
        gid = t["groupIds"][-1]
        members = [e for e in data["elements"] if gid in (e.get("groupIds") or [])]
        assert any(e["type"] == "text" for e in members), "label grouped with its shape"


def test_render_into_existing_doc_and_auto_direction():
    d = Doc()
    d.text(0, 0, "above", size=20)
    box = chat(direction="auto").render(d, x=200, y=300)
    xs = [e["x"] for e in d.elements[1:]]
    ys = [e["y"] for e in d.elements[1:]]
    assert min(xs) >= 200 - 1 and min(ys) >= 300 - 1, (min(xs), min(ys))
    assert box.x == 200 and box.y == 300 and box.w > 0 and box.h > 0
    L = chat(direction="auto").layout()
    assert L["w"] > 1.2 * L["h"], (L["w"], L["h"])   # auto keeps a landscape board...
    assert L["w"] + 90 <= 2400 and L["h"] + 150 <= 1300, (L["w"], L["h"])   # ...inside one screen


def test_elbowed_arrows_carry_fixed_points():
    need_elk()
    s = thumbnails()
    s.elbowed = True
    for a in arrows(s.render().to_dict()):
        assert a["elbowed"] is True
        for k in ("startBinding", "endBinding"):
            fp = a[k]["fixedPoint"]
            assert len(fp) == 2 and all(0 <= v <= 1 for v in fp), fp


# ----------------------------------------------------------------- fallback ----
def test_fallback_layout_without_elk():
    real = system.have_elk
    system.have_elk = lambda: False
    try:
        for f in SAMPLES:
            for direction in ("right", "down"):
                s = f(direction=direction)
                data = s.render().to_dict()
                assert s.engine == "fallback"
                assert integrity(data) == [], (f.__name__, integrity(data)[:4])
                assert not [p for p in lint(data) if p.startswith("ERROR")]
                L = s.layout()
                boxes = list(L["nodes"].values())
                for i, a in enumerate(boxes):
                    for b in boxes[i + 1:]:
                        assert not overlaps(a, b), (f.__name__, direction)
                for zid, zb in L["zones"].items():   # zones hold exactly their members
                    for k, b in L["nodes"].items():
                        if zid not in s._zone_chain(s.nodes[k]["zone"]):
                            assert not overlaps(zb, b), (f.__name__, direction, zid, k)
        assert lint(thumbnails().render().to_dict()) == []
    finally:
        system.have_elk = real


def test_without_icons_module():
    real = system.icons
    system.icons = None
    try:
        data = thumbnails().render().to_dict()
        assert not any((e.get("customData") or {}).get("icon") for e in data["elements"])
        assert integrity(data) == [] or not HAVE_ELK
    finally:
        system.icons = real


# -------------------------------------------------------- tiers (default) ----
def test_default_layout_is_tier_columns_and_landscape():
    for f in SAMPLES:
        s = f(direction=None)
        L = s.layout()
        assert s.engine == "tiers", s.engine
        assert L["w"] > L["h"], (f.__name__, L["w"], L["h"])
        assert L["w"] <= 2400 and L["h"] <= 1400, (f.__name__, L["w"], L["h"])
        cells = s._cells()
        for k, n in s.nodes.items():   # same tier → same column
            for k2, n2 in s.nodes.items():
                if s._tier_of(n) == s._tier_of(n2) and n["kind"] not in system.SERVICE:
                    assert cells[k][0] == cells[k2][0] or n2["kind"] in system.SERVICE, (k, k2)


def test_tier_and_grid_boards_are_sound():
    boards = [f(direction=None) for f in SAMPLES] + [_flow("flow-checkout.py"), _flow("flow-refund.py")]
    for s in boards:
        data = s.render().to_dict()
        assert integrity(data) == [], (s.title, integrity(data)[:4])
        assert lint(data) == [], (s.title, lint(data)[:5])
        G = s.layout()
        boxes = list(G["boxes"].values()) + [a["box"] for a in G["abox"]]
        for i, a in enumerate(boxes):   # boxes and their notes never overlap each other
            for b in boxes[i + 1:]:
                assert not overlaps(a, b), s.title
        for r in G["routes"]:           # every route orthogonal
            for (x1, y1), (x2, y2) in zip(r["pts"], r["pts"][1:]):
                assert abs(x1 - x2) < 0.01 or abs(y1 - y2) < 0.01


def _flow(name):
    import runpy
    import io
    import contextlib
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references", "examples", name)
    with contextlib.redirect_stdout(io.StringIO()):
        cwd = os.getcwd()
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                ns = runpy.run_path(path, run_name="flow")
            finally:
                os.chdir(cwd)
    return ns["s"]


def test_grid_flow_model():
    s = System("CHECKOUT", style="section")
    s.card("shop", "Mac · Chrome   Shop SPA", at=(0, 0), button="Pay")
    s.node("cart", "Cart check", at=(1, 0))
    s.state("empty", "Cart EMPTY", tone="err", at=(1, 1))
    s.record("cart", "WRITE  orders", "order_id · status = PENDING")
    s.edge("shop", "cart", "POST /checkout", detail="{ cart_id }")
    s.edge("cart", "empty", "no items")
    s.edge("empty", "shop", "409 cart_empty", tone="err", via="bottom")
    s.outcome("nothing charged", tone="ok", near="shop")
    assert s.check() == [], s.check()
    assert s._mode() == "grid" and not s._numbered()
    G = s.layout()
    assert G["routes"][2]["kind"] == "ch-bottom"
    data = s.render().to_dict()
    texts = {e["text"] for e in data["elements"] if e["type"] == "text"}
    assert {"CHECKOUT", "WRITE  orders", "{ cart_id }", "nothing charged", "Cart EMPTY"} <= texts
    assert integrity(data) == []
    bad = System("x")
    bad.node("a", "A", at=(0, 0))
    bad.node("b", "B", at=(0, 0))
    bad.node("c", "C")
    bad.record("zz", "WRITE t")
    errs = "\n".join(bad.check())
    assert "share cell" in errs and "every node needs at=" in errs and "unknown node 'zz'" in errs


def test_brand_logos_and_kind_icons():
    if system.icons is None:
        raise Skip("icons.py missing")
    s = System("x")
    s.node("db", "orders", kind="db", tech="Postgres 16")
    s.node("q", "events", kind="queue", tech="Kafka")
    s.node("api", "API", kind="service", tech="Go · gRPC")
    s.node("plain", "Billing", kind="service", tech="gRPC")
    s.node("app", "Rider app", kind="mobile", tech="JS · iOS · Android")
    s.node("push", "Push", kind="service", tech="APNs · FCM")
    s.node("c", "sessions", kind="cache", tech="in-memory")
    s.node("lb", "LB", kind="lb", tech="L7")
    m = {k: s._measure_node(n) for k, n in s.nodes.items()}
    assert m["db"]["icon"] == "logo:postgresql" and m["q"]["icon"] == "logo:apachekafka"
    assert m["api"]["icon"] == "logo:go", "a language leading a service's tech is its logo"
    assert m["plain"]["icon"] is None, "a plain service gets no gear"
    assert m["app"]["icon"] == system.icons.KIND["mobile"], "only the primary tech counts; JS isn't a client logo"
    assert m["push"]["icon"] is None, "no FCM/Firebase logo from a secondary token"
    assert m["c"]["icon"] is None, "a cylinder gets a brand logo or nothing"
    assert m["lb"]["icon"] == system.icons.KIND["lb"]


def test_numbering_warns_on_two_stories():
    s = url_shortener()
    for e in s.edges:
        e["step"] = None
    assert any("two stories" in p for p in s.check())
    assert not any("two stories" in p for p in url_shortener().check())
    assert not any("two stories" in p for p in chat().check()), "fan-out from one actor is one story"


def test_parallel_edges_merge_and_fanout_labels_once():
    s = System("x")
    s.node("a", "A", tech="Go")
    s.node("b", "B", tech="Go")
    s.node("c", "C", kind="pod")
    s.node("d", "D", kind="pod")
    s.edge("a", "b", "GetCart", step="C3")
    s.edge("a", "b", "EmptyCart", step="C9")
    s.edge("a", ["c", "d"], "creates", step=False)
    texts = s._label_texts(200, 4)
    assert texts[0]["text"] == "C3\u00a0\u00a0GetCart\nC9\u00a0\u00a0EmptyCart" and texts[1] is None
    assert texts[2]["text"] == "creates" and texts[3]["text"] == ""
    data = s.render().to_dict()
    assert len(arrows(data)) == 3 and integrity(data) == []


def test_state_machine_primitives_and_self_loops():
    s = System("Order states", numbered=False)
    s.initial("start", at=(0, 0))
    s.node("pending", "PENDING", at=(1, 0))
    s.node("paid", "PAID", at=(2, 0))
    s.final("cancelled", "CANCELLED", tone="err", at=(1, 1))
    s.final("end", at=(3, 0))
    s.edge("start", "pending")
    s.edge("pending", "paid", "payment.succeeded")
    s.edge("pending", "pending", "payment.failed [attempts < 3]")
    s.edge("pending", "cancelled", "timeout 30m", tone="err")
    s.edge("paid", "end")
    assert s.check() == [], s.check()
    G = s.layout()
    assert G["routes"][2]["kind"] == "loop"
    data = s.render().to_dict()
    assert integrity(data) == [] and lint(data) == [], lint(data)[:4]
    assert any(e["type"] == "ellipse" and e["backgroundColor"] == excal.INK for e in data["elements"])


def test_tiers_spread_call_chains_and_bump_followers():
    s = System("x")
    s.node("u", "Users", kind="users")
    s.node("ing", "Ingress", kind="gateway", tech="nginx")
    s.node("svc", "Service", kind="lb", tech="ClusterIP")
    for i in range(5):
        s.node(f"s{i}", f"svc{i}", kind="service", tech="Go")
    s.edge("u", "ing", "GET /")
    s.edge("ing", "svc", "route")
    s.edge("svc", "s0", "call")
    for i in range(4):
        s.edge(f"s{i}", f"s{i + 1}", f"call {i}")
    cells = s._cells()
    assert cells["svc"][0] >= cells["ing"][0], "a Service fed by the Ingress never sits left of it"
    assert len({cells[f"s{i}"][0] for i in range(5)}) > 1, "a call chain spreads over columns"
    L = s.layout()
    assert L["w"] > L["h"]


def test_grid_zone_swallowing_warns():
    s = System("x")
    s.zone("z", "Zone")
    s.node("a", "A", zone="z", at=(0, 0))
    s.node("b", "B", zone="z", at=(2, 0))
    s.node("c", "C", at=(1, 0))
    s.edge("a", "c", "x")
    s.edge("c", "b", "y")
    assert any("swallow" in p and "'c'" in p for p in s.check())


def test_level_marks_make_the_hld():
    def build(level):
        s = System("x", level=level)
        s.zone("vpc", "VPC")
        s.zone("data", "Data", parent="vpc", level=2)
        s.node("u", "Users", kind="users")
        s.node("api", "API", zone="vpc", tech="Go")
        s.node("kgs", "Key-gen", zone="vpc", tech="Go", level=2)
        s.node("db", "urls", kind="db", zone="data", tech="Postgres")
        s.edge("u", "api", "POST /urls")
        s.edge("api", "kgs", "next range")
        s.edge("api", "db", "INSERT", level=3)
        return s
    s1 = build(1)
    G = s1.layout()
    assert set(G["boxes"]) == {"u", "api", "db"} and "data" not in G["zones"], G["zones"]
    assert sum(1 for r in G["routes"] if r) == 1
    G3 = build(3).layout()
    assert set(G3["boxes"]) == {"u", "api", "kgs", "db"} and "data" in G3["zones"]
    big = System("x", level=1)
    for i in range(8):
        big.node(f"n{i}", f"N{i}", tech="Go")
    for i in range(7):
        big.edge(f"n{i}", f"n{i + 1}", f"call {i}")
    assert any("HLD should be ≤7 boxes" in p for p in big.check())


def test_render_prints_check_lines():
    import io, contextlib
    s = System("x")
    s.node("a", "A", tech="Go")
    s.node("b", "B", tech="Go")
    s.edge("a", "b")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        s.render()
    lines = [l for l in buf.getvalue().splitlines() if l.startswith("check: ")]
    assert lines and lines[0].startswith("check: WARN"), lines
    buf = io.StringIO()
    t = System("y")
    t.node("a", "A", tech="Go")
    t.node("b", "B", tech="Go")
    t.edge("a", "b", "GET /x")
    with contextlib.redirect_stdout(buf):
        t.render()
    assert "check: clean" in buf.getvalue()


def test_fanout_shares_one_step_and_only_fanout_dedupes():
    s = System("x")
    s.node("rs", "ReplicaSet", tech="k8s")
    s.node("a", "A", kind="pod")
    s.node("b", "B", kind="pod")
    s.node("c", "C", kind="pod")
    s.node("z", "Z", tech="Go")
    s.edge("rs", ["a", "b"], "creates")
    s.edge("rs", "c", "creates")      # an independent edge with the same text keeps its label
    s.edge("z", "a", "probe")
    nums = s._numbers()
    assert nums[0] == nums[1] == "1" and nums[2] == "2", nums
    t = s._label_texts(200, 4)
    assert t[0]["text"] and t[1]["text"] == "" and t[2]["text"], t
    m = System("y")
    m.node("o", "O", at=(0, 0))
    m.node("p", "P", at=(1, 0))
    m.edge("o", "p", "GetCart", step=3)
    m.edge("o", "p", "EmptyCart", step=9)
    assert m._label_texts(320, 3)[0]["text"] == "3\u00a0\u00a0GetCart\n9\u00a0\u00a0EmptyCart"
    zt = System("w")
    zt.zone("k8s", "Cluster")
    zt.node("u", "Users", kind="users")
    zt.node("p", "Pod", kind="pod", zone="k8s")
    zt.edge("u", "k8s", "HTTPS")
    assert not any("isolated" in w for w in zt.check()), zt.check()


def test_side_and_via_are_validated():
    s = System("x")
    s.node("a", "A")
    s.note("a", "x", side="bottom")
    s.record("a", "WRITE t", side="top")
    assert [a["side"] for a in s.anns] == ["below", "above"]
    for bad in (lambda: s.note("a", "x", side="middle"), lambda: s.edge("a", "a", "x", via="around")):
        try:
            bad()
        except ValueError as ex:
            assert "use one of" in str(ex)
        else:
            raise AssertionError("no ValueError")


def test_language_logos_only_when_they_distinguish():
    if system.icons is None:
        raise Skip("icons.py missing")
    s = System("x")
    for i in range(3):
        s.node(f"g{i}", f"svc{i}", kind="service", tech="Go")
    s.node("py", "ml", kind="service", tech="Python")
    s.node("db", "orders", kind="db", tech="Postgres")
    m = {k: s._measure_node(n) for k, n in s.nodes.items()}
    assert m["g0"]["icon"] is None and m["py"]["icon"] is None, "three Go boxes: languages say nothing"
    assert m["db"]["icon"] == "logo:postgresql", "brands stay"
    assert system.icons.KIND["sms"] != system.icons.KIND["email"] != system.icons.KIND["push"]


def test_dashed_labels_sit_beside_their_line():
    need_elk()
    s = url_shortener(direction=None)
    G = s.layout()
    for i, (e, pl) in enumerate(zip(s.edges, G["placed"])):
        if pl and e["async"] and G["labels"][i] and not G["labels"][i]["free"]:
            assert pl["beside"], e["label"]   # Excalidraw's export doesn't mask dashed lines


def test_excalidraw_import_changes_nothing():
    """Excalidraw's own restoreElements must keep every binding, label and route."""
    try:
        import render
        r = render.Renderer()
        r.start()
    except Exception as ex:   # no browser / renderer here
        raise Skip(f"renderer unavailable: {ex}")
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for s in (url_shortener(direction=None), _flow("flow-checkout.py"), _flow("flow-refund.py")):
                info = r.render(s.render().to_dict(), __import__("pathlib").Path(tmp) / "x.png")
                assert not info.get("repairs"), (s.title, info.get("repairs")[:4])
    finally:
        r.close()


# -------------------------------------------------------------------- excal ----
def test_library_size_uses_points_only():
    import tempfile
    lib = {"type": "excalidrawlib", "version": 2, "libraryItems": [{"name": "zig", "elements": [
        {"type": "line", "x": 100, "y": 100, "width": 50, "height": 30,
         "points": [[0, 0], [-50, 30]], "isDeleted": False}]}]}
    with tempfile.NamedTemporaryFile("w", suffix=".excalidrawlib", delete=False) as fh:
        json.dump(lib, fh)
    try:
        assert Library(fh.name).size("zig") == (50, 30)
    finally:
        os.unlink(fh.name)


def test_text_size_uses_font_metrics_when_present():
    m = excal._metrics().get(excal.HAND)
    w, h = text_size("Hello", 20)
    if m:
        want = sum(m["adv"].get(c, m["default"]) for c in "Hello") * 20
        assert abs(w - want) < 1e-6 and abs(h - 20 * m.get("lineHeight", 1.25)) < 1e-6
    else:
        assert w > 0 and h == 25


def test_connect_binds_and_never_goes_diagonal():
    d = Doc()
    a = d.box(0, 0, "A")
    b = d.box(400, 300, "B")
    st = d.store(800, 0, "urls\nPK code")
    q = d.queue(0, 500, "clicks")
    for arr in (d.connect(a, b, "GET /x"), d.connect(b, st, "SELECT"), d.connect(a, q, "publish", from_side="bottom")):
        assert arr["startBinding"] and arr["endBinding"]
        for (x1, y1), (x2, y2) in zip(arr["points"], arr["points"][1:]):
            assert abs(x1 - x2) < 0.01 or abs(y1 - y2) < 0.01
    data = d.to_dict()
    els = {e["id"]: e for e in data["elements"]}
    for arr in arrows(data):
        for k in ("startBinding", "endBinding"):
            assert arr["id"] in [x["id"] for x in els[arr[k]["elementId"]]["boundElements"]]
    diag = d.connect(a, st, via="diag")
    assert len(diag["points"]) == 2
    nob = d.connect(a, b, bind=False)
    assert nob["startBinding"] is None


def test_store_and_queue_are_grouped_bindable():
    d = Doc()
    st = d.store(0, 0, "Postgres\n(primary)")
    assert st.el["type"] == "rectangle" and st.el["strokeColor"] == "transparent"
    texts = [e for e in d.elements if e["type"] == "text"]
    assert len(texts) == 1 and texts[0]["fontFamily"] == excal.HAND, "'(primary)' is name, not schema"
    gids = {tuple(e["groupIds"]) for e in d.elements}
    assert len(gids) == 1 and gids != {()}
    d2 = Doc()
    d2.store(0, 0, "messages\nPK chat_id\nCK ts DESC")
    assert [e["fontFamily"] for e in d2.elements if e["type"] == "text"] == [excal.HAND, excal.MONO]
    d3 = Doc()
    q = d3.queue(0, 0, "")
    assert not [e for e in d3.elements if e["type"] == "text"], "no empty text element"
    q2 = d3.queue(300, 0, "click-events")
    t = [e for e in d3.elements if e["type"] == "text"][0]
    assert q2.x < t["x"] and t["x"] + t["width"] < q2.right, "label inside the queue"


def test_sequence_err_arrows_red_and_masks_grouped():
    d = Doc()
    s = Sequence(d, 0, 0, "Checkout", ["Web", "API", "DB", "Stripe"])
    s.msg("Web", "Stripe", "POST /charge (skips lifelines)")
    s.ret("Stripe", "Web", "402 card declined", tone="err")
    s.finish()
    arrs = [e for e in d.elements if e["type"] == "arrow"]
    assert arrs[-1]["strokeColor"] == excal.ERR and arrs[-1]["strokeStyle"] == "dashed"
    els = {e["id"]: e for e in d.elements}
    for m in [e for e in d.elements if (e.get("customData") or {}).get("mask")]:
        assert m["groupIds"], "mask grouped with its text"
        mates = [e for e in d.elements if e is not m and e["type"] == "text"
                 and m["groupIds"][0] in (e.get("groupIds") or [])]
        assert mates, "mask shares a group with a text"


def test_real_frame_adopts_children():
    d = Doc()
    d.frame(0, 0, 800, 400, "CHECKOUT", real=True)
    a, b = d.box(80, 120, "Cart"), d.box(480, 120, "Payments")
    d.connect(a, b, "POST /charge")
    data = d.to_dict()
    f = [e for e in data["elements"] if e["type"] == "frame"][0]
    assert f["name"] == "CHECKOUT"
    assert all(e.get("frameId") == f["id"] for e in data["elements"] if e is not f)
    assert data["elements"][-1] is f, "frame sits right after its children"


if __name__ == "__main__":
    fails = skips = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Skip as ex:
                skips += 1
                print("skip", name, "-", ex)
            except Exception as ex:  # noqa: BLE001
                fails += 1
                print("FAIL", name, "-", type(ex).__name__, str(ex)[:300])
    print(f"\n{fails} failed, {skips} skipped" + ("" if HAVE_ELK else " (no ELK)"))
    sys.exit(1 if fails else 0)
