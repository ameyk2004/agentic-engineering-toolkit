"""Tests for excal.Sequence layout: auto gaps, fitted margins, compact rows,
notes that never cross a lifeline, two frames side by side, and out().
Run: python3 tests/test_sequence.py   (also works under pytest)"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import excal  # noqa: E402
from excal import Doc, Sequence, out  # noqa: E402
from render import lint  # noqa: E402

P = ["Client", "API", "DB"]


def texts(d, s):
    return [e for e in d.elements if e["type"] == "text" and e.get("text") == s]


def test_two_frames_side_by_side():
    d = Doc()
    a = Sequence(d, 0, 0, "Checkout (1/2)", P)
    a.msg("Client", "API", "POST /orders", sub="{ cart_id }")
    a.msg("API", "DB", "INSERT orders")
    a.side("Client", "keeps order_id", arrow_to="order_id = o_42")
    fa = a.finish()
    b = Sequence(d, fa.right + 80, fa.y, "Checkout (2/2)", P)
    b.ret("DB", "API", "row")
    b.ret("API", "Client", "201 Created", tone="ok", note="IF stock ok")
    fb = b.finish()
    assert fb.x == fa.right + 80 and fb.y == fa.y, "second frame sits where it was put"
    assert fa.h > 0 and fb.h > 0 and fb.w > 0
    issues = [i for i in lint(d.to_dict()) if i.startswith("ERROR") or "overlap" in i]
    assert not issues, issues


def test_auto_gap_follows_labels():
    d = Doc()
    s = Sequence(d, 0, 0, "T", P)
    s.msg("Client", "API", "POST /a/very/long/path/that/needs/room?with=query&and=more")
    s.msg("API", "DB", "GET")
    s.finish()
    c = s.col
    assert c["API"] - c["Client"] > c["DB"] - c["API"], "wide label gets the wider gap"
    assert c["DB"] - c["API"] == Sequence.MIN_GAP
    assert c["API"] - c["Client"] <= Sequence.MAX_GAP
    f = [e for e in d.elements if e["type"] == "rectangle" and e["width"] > 600][0]
    first = [e for e in d.elements if e["type"] == "rectangle" and e.get("boundElements")][0]
    assert first["x"] - f["x"] == Sequence.PAD, "fitted left margin"


def test_notes_never_cross_the_next_lifeline():
    for gap in ("auto", 300):
        d = Doc()
        s = Sequence(d, 0, 0, "T", P, gap=gap)
        s.msg("API", "Client", "200", note="IF the cached copy is still fresh enough to serve as is")
        s.side("API", "local work that is described at some length", side="right")
        s.finish()
        for t in [e for e in d.elements if e["type"] == "text" and e["x"] > s.col["API"]]:
            if t["y"] > s.top + s.box_h:
                crosses = t["x"] < s.col["DB"] < t["x"] + t["width"]
                assert not crosses, (gap, t["text"])


def test_rows_are_compact():
    d = Doc()
    s = Sequence(d, 0, 0, "T", P)
    for i in range(13):
        s.msg("Client", "API", f"GET /items/{i}", sub="If-None-Match: v7")
    f = s.finish()
    assert f.h <= 1500, f.h          # was ~1900 for the same rows
    d2 = Doc()
    s2 = Sequence(d2, 0, 0, "T", P)
    for i in range(13):
        s2.msg("Client", "API", f"GET /items/{i}")
    assert s2.finish().h <= 1150


def test_reading_col_early_fixes_layout():
    d = Doc()
    s = Sequence(d, 0, 0, "T", P)
    s.msg("Client", "API", "GET /x")
    x = s.col["Client"]                     # layout now fixed
    s.msg("API", "DB", "SELECT")            # drawn immediately
    s.finish()
    assert s.col["Client"] == x
    assert len([e for e in d.elements if e["type"] == "arrow"]) == 2


def test_out_default_and_argv():
    saved = sys.argv
    try:
        sys.argv = ["build.py"]
        assert out("login") == "diagrams/login.excalidraw"
        assert out("login.excalidraw") == "diagrams/login.excalidraw"
        sys.argv = ["build.py", "/tmp/x.excalidraw"]
        assert out("login") == "/tmp/x.excalidraw"
    finally:
        sys.argv = saved
    assert "out" in excal.__all__


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as ex:  # noqa: BLE001
                fails += 1
                print("FAIL", name, "-", type(ex).__name__, str(ex)[:300])
    print(f"\n{fails} failed")
    sys.exit(1 if fails else 0)
