"""Regression tests for the flow pipeline. Run: python3 tests/test_flow.py
They guard the original failure mode: a syntactically valid but behaviorally
empty flow (boxes named after functions, one arrow to 'DB')."""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from flow import Flow
from render import lint

def shallow():
    f = Flow("Place order (shallow)")
    f.lane("app", "App")
    f.start("s", "place order", lane="app")
    f.action("a", "handleCheckout", lane="app")
    f.action("b", "validateCart", lane="app")
    f.action("c", "createOrder", lane="app")
    f.action("d", "sendReceipt", lane="app")
    f.end("e", "done", lane="app")
    for x, y in zip("sabcd", "abcde"): f.edge(x, y)
    return f

def good():
    f = Flow("Place order (good)")
    f.lane("b", "Web app"); f.lane("s", "Orders API"); f.lane("db", "DB")
    f.start("click", "customer clicks Pay", lane="b")
    f.action("post", "POST /orders", lane="b", detail="{ cart_id, Idempotency-Key }")
    f.decision("ok", "all items in stock?", lane="s")
    f.data("w", "write", "orders", lane="db", fields=["order_id = uuid", "cart_id", "status = PENDING"])
    f.artifact("ck", "order receipt", lane="b", state="stored", contents="order_id · total · ETA")
    f.end("yes", "201 order placed", lane="b", tone="ok")
    f.end("no", "409 out of stock", lane="b", tone="err")
    f.edge("click", "post"); f.edge("post", "ok")
    f.edge("ok", "w", "in stock"); f.edge("ok", "no", "out of stock", tone="err")
    f.edge("w", "ck", "201 + body"); f.edge("ck", "yes")
    return f

def test_shallow_flow_is_flagged():
    probs = shallow().check()
    assert any("call chain, not a flow" in p for p in probs), probs
    assert sum("bare function name" in p for p in probs) >= 3, probs

def test_good_flow_passes():
    assert good().check() == []

def test_decision_needs_labelled_branches():
    f = good()
    f.edges = [e for e in f.edges if not (e["src"] == "ok" and e["dst"] == "no")]
    probs = f.check()
    assert any("needs ≥2" in p for p in probs), probs
    f = good()
    for e in f.edges:
        if e["src"] == "ok": e["label"] = None
    assert any("no branch label" in p for p in f.check())

def test_write_without_fields_warns():
    f = good(); f.nodes["w"]["fields"] = []
    assert any("what is persisted" in p for p in f.check())

def test_unreachable_and_dead_end():
    f = good(); f.action("orphan", "nobody calls this", lane="s")
    assert any("unreachable" in p for p in f.check())
    f = good(); f.edges = [e for e in f.edges if e["src"] != "ck"]
    assert any("dead end" in p for p in f.check())

def test_layout_has_no_overlapping_nodes():
    L = good().layout()
    boxes = list(L["pos"].values())
    for i, a in enumerate(boxes):
        for b in boxes[i+1:]:
            assert a.right <= b.x or b.right <= a.x or a.bottom <= b.y or b.bottom <= a.y

def test_render_is_lint_clean():
    d = good().render()
    issues = lint(d.to_dict())
    assert issues == [], issues

def test_model_roundtrip_keeps_branches():
    m = good().to_dict()
    assert sum(n["kind"] == "decision" for n in m["nodes"]) == 1
    assert sum(1 for e in m["edges"] if e["label"]) >= 3
    data = [n for n in m["nodes"] if n["kind"] == "data"][0]
    assert data["op"] == "write" and len(data["fields"]) == 3

if __name__ == "__main__":
    import inspect
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try: fn(); print("ok  ", name)
            except Exception as ex: fails += 1; print("FAIL", name, "-", ex)
    sys.exit(1 if fails else 0)
