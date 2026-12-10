"""Tests for render.lint (integrity + geometry checks), the compact report,
metrics.json and the viz.py one-shot runner. Stdlib only.
Run: python3 tests/test_render.py   (also works under pytest)"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import render  # noqa: E402
from render import lint, compact, summary  # noqa: E402

_n = [0]


def _id(prefix):
    _n[0] += 1
    return f"{prefix}{_n[0]}"


def rect(x, y, w, h, **kw):
    e = {"id": _id("r"), "type": "rectangle", "x": x, "y": y, "width": w, "height": h,
         "strokeStyle": "solid", "strokeColor": "#1e1e1e", "roughness": 0, "groupIds": [], "boundElements": None}
    e.update(kw)
    return e


def text(x, y, s, size=20, w=None, **kw):
    tw = w if w is not None else render.text_width(s, size, 5) or len(s) * size * 0.55
    e = {"id": _id("t"), "type": "text", "x": x, "y": y, "width": tw, "height": size * 1.25 * (s.count("\n") + 1),
         "text": s, "originalText": s, "fontSize": size, "fontFamily": 5, "textAlign": "left",
         "verticalAlign": "top", "lineHeight": 1.25, "containerId": None, "groupIds": [], "roughness": 0}
    e.update(kw)
    return e


def arrow(*pts, kind="arrow", **kw):
    x0, y0 = pts[0]
    e = {"id": _id("a"), "type": kind, "x": x0, "y": y0, "width": 0, "height": 0,
         "points": [[px - x0, py - y0] for px, py in pts], "strokeStyle": "solid", "roughness": 0,
         "groupIds": [], "startBinding": None, "endBinding": None}
    e.update(kw)
    return e


def bind(a, start=None, end=None):
    for k, el in (("startBinding", start), ("endBinding", end)):
        if el is not None:
            a[k] = {"elementId": el["id"], "focus": 0, "gap": 4}
            el["boundElements"] = (el.get("boundElements") or []) + [{"type": "arrow", "id": a["id"]}]
    return a


def labelled(x, y, w, h, s, size=20):
    r = rect(x, y, w, h)
    tw = render.text_width(s, size, 5)
    t = text(x + (w - tw) / 2, y + (h - size * 1.25) / 2, s, size, textAlign="center", containerId=r["id"])
    r["boundElements"] = [{"type": "text", "id": t["id"]}]
    return r, t


def scene(*els, files=None):
    return {"type": "excalidraw", "elements": list(els), "files": files or {}}


def has(issues, needle, sev=None):
    return any(needle in i and (sev is None or i.startswith(sev)) for i in issues)


# ------------------------------------------------------------------ clean ----
def test_clean_bound_scene_has_no_issues():
    a, at = labelled(0, 0, 200, 80, "API")
    b, bt = labelled(400, 0, 200, 80, "DB")
    ar = bind(arrow((204, 40), (396, 40)), a, b)
    lab = text(240, 0, "SELECT", 16)
    assert lint(scene(a, at, b, bt, ar, lab)) == []


# -------------------------------------------------------------- integrity ----
def test_duplicate_ids_are_errors():
    r1, r2 = rect(0, 0, 100, 50), rect(300, 0, 100, 50)
    r2["id"] = r1["id"]
    assert has(lint(scene(r1, r2)), "duplicate id", "ERROR")


def test_binding_to_missing_element():
    a, at = labelled(0, 0, 200, 80, "API")
    ar = bind(arrow((204, 40), (396, 40)), a)
    ar["endBinding"] = {"elementId": "ghost", "focus": 0, "gap": 4}
    issues = lint(scene(a, at, ar))
    assert has(issues, "binding to missing element", "ERROR"), issues


def test_bound_elements_entry_to_missing_element():
    r = rect(0, 0, 200, 80, boundElements=[{"type": "arrow", "id": "nope"}])
    assert has(lint(scene(r)), "boundElements → missing element", "ERROR")


def test_bound_text_whose_container_is_missing():
    t = text(10, 10, "orphan", containerId="gone")
    assert has(lint(scene(t)), "bound text without container", "ERROR")


def test_unmirrored_binding_is_a_warning():
    a, at = labelled(0, 0, 200, 80, "API")
    ar = arrow((204, 40), (396, 40))
    ar["startBinding"] = {"elementId": a["id"], "focus": 0, "gap": 4}   # a.boundElements lacks the arrow
    assert has(lint(scene(a, at, ar)), "binding not mirrored", "WARN")


def test_image_without_file_data():
    im = {"id": "i1", "type": "image", "x": 0, "y": 0, "width": 40, "height": 40, "fileId": "f1", "groupIds": []}
    assert has(lint(scene(im)), "image without file data", "ERROR")
    assert not has(lint(scene(im, files={"f1": {"dataURL": "data:,"}})), "image without file data")


# ------------------------------------------------------------- bound text ----
def test_bound_text_overflowing_its_box():
    r, t = labelled(0, 0, 120, 60, "a much longer label than fits")
    issues = lint(scene(r, t))
    assert has(issues, "label overflows its box", "ERROR"), issues
    r, t = labelled(0, 0, 400, 60, "a much longer label than fits")
    assert lint(scene(r, t)) == []


def test_bound_text_eating_the_padding_is_only_a_warning():
    s = "edge to edge"
    w = render.text_width(s, 20, 5)
    r, t = labelled(0, 0, w + 4, 60, s)   # fits inside the stroke, not inside the 5px padding
    issues = lint(scene(r, t))
    assert has(issues, "label fills its box", "WARN") and not has(issues, "", "ERROR"), issues


# ------------------------------------------------------------ readability ----
def test_text_under_12px():
    assert has(lint(scene(text(0, 0, "tiny", 10))), "text under 12px", "WARN")
    assert not has(lint(scene(text(0, 0, "ok", 12))), "text under 12px")


# ----------------------------------------------------------------- frames ----
def test_element_outside_its_frame():
    f = {"id": "f", "type": "frame", "x": 0, "y": 0, "width": 300, "height": 200, "name": "F", "groupIds": [],
         "strokeStyle": "solid", "strokeColor": "#bbb"}
    inside, outside = rect(20, 20, 100, 60, frameId="f"), rect(250, 20, 100, 60, frameId="f")
    issues = lint(scene(f, inside, outside))
    assert sum("outside its frame" in i for i in issues) == 1, issues
    assert has(lint(scene(rect(0, 0, 10, 10, frameId="nof"))), "frameId → missing frame", "ERROR")


# --------------------------------------------------------- floating arrows ----
def test_floating_arrow_only_when_diagram_uses_bindings():
    a, at = labelled(0, 0, 200, 80, "A")
    b, bt = labelled(400, 0, 200, 80, "B")
    bound = bind(arrow((204, 40), (396, 40)), a, b)
    loose = arrow((100, 300), (500, 300))
    free = arrow((100, 400), (500, 400), customData={"free": True})
    line = arrow((100, 500), (500, 500), kind="line")
    issues = lint(scene(a, at, b, bt, bound, loose, free, line))
    assert sum("floating arrow" in i for i in issues) == 1, issues
    assert not has(lint(scene(a, at, b, bt, loose)), "floating arrow")   # nothing bound: style choice


# --------------------------------------------------------------- geometry ----
def test_long_vertical_arrow_through_label_is_caught_exactly():
    # the baseline miss: x=2120, label spans x 2096–2264; 19 samples over 3000px skipped it
    lab = text(2096, 1477, "7b  send notification", 16, w=168)
    ar = arrow((2120, 0), (2120, 3000))
    assert has(lint(scene(lab, ar)), "arrow crosses text"), lint(scene(lab, ar))


def test_arrow_touching_label_corner_is_not_a_crossing():
    lab = text(0, 0, "label", 20)
    tw = render.text_width("label", 20, 5)
    ar = arrow((tw + 2, 30), (tw + 40, -10))   # passes just past the right edge
    assert not has(lint(scene(lab, ar)), "crosses text")


def test_dashed_boundary_edge_through_text_is_flagged_but_arrows_may_cross_it():
    boundary = rect(500, 0, 600, 400, strokeStyle="dashed", strokeColor="#868e96")
    straddling = text(450, 200, "heartbeat 30s", 16)       # right across the left edge
    inside = text(520, 12, "region / VPC", 16)
    ar = arrow((300, 100), (800, 100))                    # crossing the boundary is the point
    issues = lint(scene(boundary, straddling, inside, ar))
    assert has(issues, "dashed rectangle edge crosses text") and "heartbeat" in " ".join(issues), issues
    assert not has(issues, "region / VPC") and not has(issues, "passes through"), issues


def test_dashed_line_through_text():
    lab = text(0, 0, "lifeline label", 16)
    ln = arrow((40, -50), (40, 100), kind="line", strokeStyle="dashed")
    assert has(lint(scene(lab, ln)), "dashed line crosses text")


def test_masked_label_is_fine_only_when_mask_covers_it():
    lab = text(0, 0, "masked label", 16, customData={"masked": True})
    tw = render.text_width("masked label", 16, 5)
    mask = rect(-6, -4, tw + 12, 28, strokeColor="transparent", customData={"mask": True})
    ln = arrow((40, -50), (40, 100), kind="line")
    assert lint(scene(ln, mask, lab)) == []
    small = rect(-6, -4, tw / 2, 28, strokeColor="transparent", customData={"mask": True})
    assert has(lint(scene(ln, small, lab)), "line crosses text")


def test_text_overlap_uses_real_widths():
    # stored widths say they don't touch; the real (metrics) width says they do
    a = text(0, 0, "WWWWWWWWWW", 20, w=60)
    b = text(100, 0, "next", 20)
    assert has(lint(scene(a, b)), "text overlap")


def test_image_overlaps_text_and_straddles_box():
    files = {"f": {"dataURL": "data:,"}}
    im = {"id": "i", "type": "image", "x": 0, "y": 0, "width": 32, "height": 32, "fileId": "f", "groupIds": []}
    lab = text(20, 10, "urls — primary", 16)
    box = rect(16, -40, 200, 60)
    issues = lint(scene(im, lab, box, files=files))
    assert has(issues, "image overlaps text") and has(issues, "image straddles"), issues


def test_icon_parts_are_artwork_but_icon_bbox_is_checked():
    tag = {"icon": "aws:cdn"}
    g = ["gicon"]
    hit = rect(100, 100, 48, 48, strokeColor="transparent", groupIds=g, customData={"hitbox": True, "icon": "aws:cdn"})
    inner_arrow = arrow((105, 124), (140, 124), groupIds=g, customData=tag)       # drawn inside the icon
    inner_text = text(110, 130, "CDN", 6, groupIds=g, customData=tag)              # tiny built-in label
    inner_box = rect(102, 102, 44, 44, groupIds=g, customData=tag)
    a, at = labelled(400, 100, 200, 80, "API")
    bound = bind(arrow((150, 124), (396, 124)), hit, a)                         # diagram uses bindings
    clean = lint(scene(hit, inner_arrow, inner_text, inner_box, a, at, bound))
    assert clean == [], clean
    # ...but the icon as a whole sitting on a diagram label, or an arrow through it, is a defect
    lab = text(90, 120, "edge cache label", 16)
    thru = bind(arrow((0, 140), (396, 140)), None, a)
    issues = lint(scene(hit, inner_arrow, inner_text, inner_box, a, at, bound, lab, thru))
    assert has(issues, "icon overlaps text") and has(issues, "arrow passes through icon"), issues
    assert not has(issues, "under 12px") and not has(issues, "floating arrow"), issues


def test_arrow_through_unrelated_box():
    a, at = labelled(0, 0, 100, 60, "A")
    mid, mt = labelled(300, 0, 100, 60, "M")
    b, bt = labelled(600, 0, 100, 60, "B")
    ar = bind(arrow((104, 30), (596, 30)), a, b)
    issues = lint(scene(a, at, mid, mt, b, bt, ar))
    assert has(issues, "arrow passes through a rectangle"), issues


# ----------------------------------------------------------------- report ----
def test_compact_dedupes_and_caps():
    texts = [text(0, i * 10, f"line {i}", 20) for i in range(12)]      # 11 overlapping pairs+
    issues = lint(scene(*texts)) + [f"WARN kind{i}: d" for i in range(30)] + ["ERROR boom: x"]
    lines = compact(issues)
    assert len(lines) <= render.MAX_LINES - 1, lines
    assert lines[0].startswith("ERROR boom")
    ov = [l for l in lines if l.startswith("WARN text overlap")]
    assert ov and "×" in ov[0] and "e.g." in ov[0], lines
    assert lines[-1].startswith("… +")


def test_summary_line_and_readability_hint():
    s = summary(scene(rect(0, 0, 3200, 900), text(40, 40, "small", 12)))
    assert "2 elements" in s and "canvas 3200×900" in s
    assert "downscaled ~2.0×" in s and "--crop" in s
    assert "downscaled" not in summary(scene(rect(0, 0, 1200, 800)))


# ---------------------------------------------------------------- metrics ----
def test_metrics_json_shape_and_widths():
    m = json.loads((SCRIPTS / "metrics.json").read_text(encoding="utf-8"))
    assert m["version"] == 1
    for f in ("5", "3", "2"):
        fm = m["fonts"][f]
        assert set(fm) >= {"default", "adv", "lineHeight"} and 0.3 < fm["default"] < 0.8
        assert all(chr(c) in fm["adv"] for c in range(32, 127)) and "→" in fm["adv"]
    mono = m["fonts"]["3"]["adv"]
    assert abs(mono["i"] - mono["W"]) < 1e-3                      # Cascadia is monospaced
    assert render.text_width("WWW", 20) > render.text_width("iii", 20) * 1.8


# -------------------------------------------------------------------- viz ----
BUILD = r'''
import json, sys
bad = len(sys.argv) > 1
els = [
  {"id": "b1", "type": "rectangle", "x": 0, "y": 0, "width": 200, "height": 80, "strokeColor": "#1e1e1e",
   "strokeStyle": "solid", "roughness": 0, "groupIds": [], "boundElements": None, "angle": 0,
   "backgroundColor": "transparent", "fillStyle": "solid", "strokeWidth": 2, "opacity": 100, "frameId": None,
   "roundness": None, "seed": 1, "version": 1, "versionNonce": 1, "isDeleted": False, "updated": 1,
   "link": None, "locked": False},
]
if "{BAD}" == "1":
    els[0]["boundElements"] = [{"type": "arrow", "id": "ghost"}]
json.dump({"type": "excalidraw", "version": 2, "elements": els, "appState": {}, "files": {}},
          open("out/tiny.excalidraw", "w"))
print("hello from the build")
print("wrote out/tiny.excalidraw  (1 elements)")
'''


def _viz(tmp, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / "viz.py"), *args], cwd=tmp,
                          capture_output=True, text=True, timeout=180)


def test_viz_smoke_lint_only():
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "out"))
        Path(tmp, "good.py").write_text(BUILD.replace("{BAD}", "0"))
        Path(tmp, "bad.py").write_text(BUILD.replace("{BAD}", "1"))
        Path(tmp, "boom.py").write_text("raise SystemExit('kaput')\n")
        Path(tmp, "silent.py").write_text("print('nothing saved')\n")
        p = _viz(tmp, "good.py", "--no-png")
        assert p.returncode == 0, p.stdout + p.stderr
        assert "out/tiny.excalidraw: 1 elements · canvas 200×80" in p.stdout and "lint: clean" in p.stdout, p.stdout
        assert "hello from the build" in p.stdout
        p = _viz(tmp, "bad.py", "--no-png")
        assert p.returncode == 1 and "ERROR boundElements → missing element" in p.stdout, p.stdout
        assert _viz(tmp, "boom.py", "--no-png").returncode == 2
        assert _viz(tmp, "silent.py", "--no-png").returncode == 2


def test_viz_smoke_png_crop_embed():
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("     (skipped: playwright not installed)")
        return
    if not (render.RENDERER / "bundle.js").exists():
        print("     (skipped: renderer not built)")
        return
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "out"))
        Path(tmp, "good.py").write_text(BUILD.replace("{BAD}", "0"))
        p = _viz(tmp, "good.py")
        assert p.returncode == 0, p.stdout + p.stderr
        png = Path(tmp, "out", "tiny.png")
        assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and "png: out/tiny.png" in p.stdout, p.stdout
        p = _viz(tmp, "out/tiny.excalidraw", "--crop", "0,0,100,40")
        assert p.returncode == 0 and Path(tmp, "out", "tiny.crop.png").exists(), p.stdout + p.stderr
        assert "png 300×120 @3×" in p.stdout, p.stdout    # zoom fits ~1600 px, capped at 3×
        p = _viz(tmp, "out/tiny.excalidraw", "--embed")
        assert p.returncode == 0, p.stdout + p.stderr
        assert b"application/vnd.excalidraw+json" in png.read_bytes()


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as ex:  # noqa: BLE001
                fails += 1
                print("FAIL", name, "-", type(ex).__name__, ex)
    sys.exit(1 if fails else 0)
