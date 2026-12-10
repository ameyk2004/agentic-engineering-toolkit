"""Lint a .excalidraw file for the usual layout/integrity mistakes and render
it to PNG so Claude can look at what it drew.

    python3 render.py a.excalidraw [b.excalidraw ...]   # lint + PNG next to each (one browser)
    python3 render.py a.excalidraw --no-png             # lint only (no browser)
    python3 render.py a.excalidraw --crop 800,200,900,500   # zoom on a scene region → temp-dir PNG
    python3 render.py a.excalidraw --embed              # PNG carries the scene (re-open/edit in Excalidraw)
    python3 render.py a.excalidraw -o out.png --scale 2 # fixed scale (default: auto, long edge ~1600 px)

The default scale fits the PNG's long edge to ~1600 px (what a model sees
without further downscaling); pass --scale 2 for a crisp deliverable.
Prefer scripts/viz.py, which runs the build script and this in one call.

Needs a one-time `bash scripts/setup.sh` (offline Excalidraw bundle + Playwright
Chromium). Lint works without it.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

SKILL = Path(__file__).resolve().parent.parent
RENDERER = SKILL / ".renderer"
METRICS = Path(__file__).resolve().with_name("metrics.json")

PREVIEW_PX = 1600   # target long edge of the auto-scaled PNG
EXPORT_PAD = 20     # px of white around the exported scene (scene units)
MAX_LINES = 15      # report budget per file

# ================================================================ metrics ====
_M: dict | None = None
_LH = {1: 1.25, 2: 1.15, 3: 1.2, 5: 1.25, 6: 1.35, 7: 1.15, 8: 1.25, 9: 1.15}


def _metrics() -> dict:
    global _M
    if _M is None:
        try:
            _M = json.loads(METRICS.read_text(encoding="utf-8"))["fonts"]
        except (OSError, ValueError, KeyError):
            _M = {}
    return _M


def text_width(s: str, size: float, font: int = 5) -> float | None:
    """Rendered width of the widest line, from metrics.json (None if no metrics)."""
    f = _metrics().get(str(font)) or _metrics().get("5")
    if not f:
        return None
    adv, d = f["adv"], f["default"]
    best = 0.0
    for line in s.split("\n"):
        w = 0.0
        for ch in line:
            a = adv.get(ch)
            if a is None:
                a = 1.0 if ord(ch) >= 0x2E80 else d   # CJK/wide glyphs are ~1em
            w += a
        best = max(best, w)
    return best * size


def _ink(t: dict) -> tuple:
    """Box the text really occupies when rendered (stored width is often a guess)."""
    x, y = t.get("x", 0), t.get("y", 0)
    w, h = t.get("width", 0), t.get("height", 0)
    s, size = t.get("text", ""), t.get("fontSize", 20)
    rw = text_width(s, size, t.get("fontFamily", 5))
    if rw is None:
        return (x, y, x + w, y + h)
    lh = t.get("lineHeight") or _LH.get(t.get("fontFamily", 5), 1.25)
    rh = (s.count("\n") + 1) * size * lh
    al = t.get("textAlign", "left")
    x0 = x + w / 2 - rw / 2 if al == "center" else (x + w - rw if al == "right" else x)
    return (x0, y, x0 + rw, y + rh)


# =================================================================== lint ====
def _box(e):
    return (e.get("x", 0), e.get("y", 0), e.get("x", 0) + e.get("width", 0), e.get("y", 0) + e.get("height", 0))


def _shrink(b, d):
    return (b[0] + d, b[1] + d, b[2] - d, b[3] - d)


def _overlap(a, b, pad=2):
    return not (a[2] <= b[0] + pad or b[2] <= a[0] + pad or a[3] <= b[1] + pad or b[3] <= a[1] + pad)


def _inside(inner, outer, tol=1):
    return (outer[0] - tol <= inner[0] and outer[1] - tol <= inner[1]
            and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol)


def _seg_in_box(p, q, b) -> float:
    """Length of segment p→q inside the open rectangle b (exact, Liang–Barsky)."""
    if b[2] <= b[0] or b[3] <= b[1]:
        return 0.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, p[0] - b[0]), (dx, b[2] - p[0]), (-dy, p[1] - b[1]), (dy, b[3] - p[1])):
        if pp == 0:
            if qq <= 0:
                return 0.0
            continue
        t = qq / pp
        if pp < 0:
            if t > t1:
                return 0.0
            t0 = max(t0, t)
        else:
            if t < t0:
                return 0.0
            t1 = min(t1, t)
    return max(0.0, t1 - t0) * math.hypot(dx, dy)


def _seg_hits_box(p, q, b, min_len: float = 1e-6) -> bool:
    """Touching an edge is not a hit; a run of ≥ min_len inside is."""
    return _seg_in_box(p, q, b) >= min_len


def _pts(e):
    x, y = e.get("x", 0), e.get("y", 0)
    return [(x + px, y + py) for px, py in (e.get("points") or [[0, 0]])]


def _pts_box(e):
    ps = _pts(e)
    return (min(p[0] for p in ps), min(p[1] for p in ps), max(p[0] for p in ps), max(p[1] for p in ps))


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _seg_x(p1, p2, p3, p4):
    """Proper intersection point of segments p1p2 and p3p4 (None if parallel / not crossing)."""
    d = (p2[0] - p1[0]) * (p4[1] - p3[1]) - (p2[1] - p1[1]) * (p4[0] - p3[0])
    if abs(d) < 1e-9:
        return None
    t = ((p3[0] - p1[0]) * (p4[1] - p3[1]) - (p3[1] - p1[1]) * (p4[0] - p3[0])) / d
    u = ((p3[0] - p1[0]) * (p2[1] - p1[1]) - (p3[1] - p1[1]) * (p2[0] - p1[0])) / d
    if 1e-6 < t < 1 - 1e-6 and 1e-6 < u < 1 - 1e-6:
        return (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1]))
    return None


def _shared_run(p, q, r, s):
    """(length, midpoint) of the stretch two segments run on top of each other
    (collinear within 1px); (0, None) if they don't."""
    L = math.hypot(q[0] - p[0], q[1] - p[1])
    if L < 1 or math.hypot(s[0] - r[0], s[1] - r[1]) < 1:
        return 0.0, None
    if abs(_cross(p, q, r)) / L > 1 or abs(_cross(p, q, s)) / L > 1:
        return 0.0, None
    ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
    a, b = sorted(((r[0] - p[0]) * ux + (r[1] - p[1]) * uy, (s[0] - p[0]) * ux + (s[1] - p[1]) * uy))
    lo, hi = max(0.0, a), min(L, b)
    if hi <= lo:
        return 0.0, None
    m = (lo + hi) / 2
    return hi - lo, (p[0] + ux * m, p[1] + uy * m)


def _pt_seg_dist(pt, p, q) -> float:
    dx, dy = q[0] - p[0], q[1] - p[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((pt[0] - p[0]) * dx + (pt[1] - p[1]) * dy) / L2))
    return math.hypot(pt[0] - p[0] - t * dx, pt[1] - p[1] - t * dy)


def _box_seg_dist(b, p, q) -> float:
    if _seg_in_box(p, q, b) > 0 or (b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]):
        return 0.0
    corners = [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]
    edges = list(zip(corners, corners[1:] + corners[:1]))
    return min([_pt_seg_dist(c, p, q) for c in corners] + [_pt_seg_dist(e, c0, c1) for e in (p, q) for c0, c1 in edges])


def _head(pts, at_end=True, length=18.0):
    """The stretch of polyline an arrowhead covers (tip back ~length px)."""
    seq = pts[::-1] if at_end else pts
    out, left = [seq[0]], length
    for a, b in zip(seq, seq[1:]):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        if d >= left:
            t = left / d if d else 0
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
            break
        out.append(b)
        left -= d
    return out


def _outline(e):
    """Edge segments of a shape's visible outline."""
    x0, y0, x1, y1 = _box(e)
    t = e["type"]
    if t == "diamond":
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        ps = [(cx, y0), (x1, cy), (cx, y1), (x0, cy)]
    elif t == "ellipse":
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
        ps = [(cx + rx * math.cos(2 * math.pi * i / 32), cy + ry * math.sin(2 * math.pi * i / 32)) for i in range(32)]
    else:
        ps = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return list(zip(ps, ps[1:] + ps[:1]))


def _core(e):
    """Inner area an arrow should never cross unless it connects to the shape."""
    b = _box(e)
    w, h = b[2] - b[0], b[3] - b[1]
    if e["type"] == "diamond":
        return (b[0] + w * 0.3, b[1] + h * 0.3, b[2] - w * 0.3, b[3] - h * 0.3)
    if e["type"] == "ellipse":
        return (b[0] + w * 0.18 + 4, b[1] + h * 0.18 + 4, b[2] - w * 0.18 - 4, b[3] - h * 0.18 - 4)
    return _shrink(b, 12)


def _q(s, n=28):
    s = " ".join(str(s).split())
    return repr(s if len(s) <= n else s[: n - 1] + "…")


def _at(b):
    return f"({int(b[0])},{int(b[1])})"


def _bound_text_max(c):
    """Excalidraw's room for a bound label (BOUND_TEXT_PADDING = 5)."""
    w, h, p = c.get("width", 0), c.get("height", 0), 5
    if c["type"] == "ellipse":
        return round(w / 2 * math.sqrt(2)) - 2 * p, round(h / 2 * math.sqrt(2)) - 2 * p
    if c["type"] == "diamond":
        return round(w / 2) - 2 * p, round(h / 2) - 2 * p
    return w - 2 * p, h - 2 * p


SHAPES = ("rectangle", "ellipse", "diamond", "frame", "magicframe")


def lint(data: dict) -> list[str]:
    """Return 'ERROR kind: detail' / 'WARN kind: detail' strings ([] = clean)."""
    out: list[str] = []

    def err(kind, detail):
        out.append(f"ERROR {kind}: {detail}")

    def warn(kind, detail):
        out.append(f"WARN {kind}: {detail}")

    raw = [e for e in data.get("elements", []) if isinstance(e, dict)]
    seen: dict[str, int] = {}
    for e in raw:
        seen[e.get("id")] = seen.get(e.get("id"), 0) + 1
    for i, n in seen.items():
        if n > 1:
            err("duplicate id", f"{i!r} ×{n}")

    els = [e for e in raw if not e.get("isDeleted")]
    by_id = {e.get("id"): e for e in els}
    files = data.get("files") or {}
    cd = lambda e: e.get("customData") or {}  # noqa: E731
    groups = lambda e: set(e.get("groupIds") or [])  # noqa: E731
    # Icon parts (customData.icon, from icons.draw / logos) are artwork: lint the icon as
    # one object (its bbox), never its internal strokes, arrows or tiny texts.
    part = lambda e: bool(cd(e).get("icon"))  # noqa: E731
    diag = [e for e in els if not part(e)]
    texts = [e for e in diag if e.get("type") == "text"]
    linear = [e for e in diag if e.get("type") in ("arrow", "line")]
    arrows = [e for e in linear if e["type"] == "arrow"]
    visible = lambda e: e.get("strokeColor") != "transparent" and not cd(e).get("mask") and not cd(e).get("hitbox")  # noqa: E731
    shapes = [e for e in diag if e.get("type") in SHAPES and visible(e)]
    solid = [e for e in shapes if e.get("strokeStyle", "solid") == "solid" and e["type"] not in ("frame", "magicframe")]
    ink = {t["id"]: _ink(t) for t in els if t.get("type") == "text"}
    # opaque objects: plain images + one entry per placed icon (keyed by tag + its group)
    objs = [{"box": _box(e), "what": "image", "ids": {e.get("id")}, "groups": groups(e)}
            for e in diag if e.get("type") == "image"]
    icons: dict[tuple, list] = {}
    for e in els:
        if part(e):
            icons.setdefault((cd(e)["icon"], (e.get("groupIds") or [e.get("id")])[0]), []).append(e)
    for (tag, _), parts in icons.items():
        hb = [p_ for p_ in parts if cd(p_).get("hitbox")]
        if hb:
            box = _box(hb[0])
        else:
            bs = [(_pts_box(p_) if p_.get("type") in ("arrow", "line") else ink.get(p_["id"], _box(p_))) for p_ in parts]
            box = (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))
        objs.append({"box": box, "what": f"icon {tag!r}", "ids": {p_.get("id") for p_ in parts},
                     "groups": set().union(*(groups(p_) for p_ in parts))})

    # ---- integrity: dangling references --------------------------------------
    for a in [e for e in els if e.get("type") in ("arrow", "line")]:
        for end in ("startBinding", "endBinding"):
            b = a.get(end)
            if b and b.get("elementId") not in by_id:
                err("binding to missing element", f"{a['type']} {a.get('id')} {end[:-7]} → {b.get('elementId')!r}")
            elif b and a.get("id") not in {x.get("id") for x in (by_id[b["elementId"]].get("boundElements") or [])}:
                warn("binding not mirrored", f"{by_id[b['elementId']]['type']} {b['elementId']} doesn't list arrow {a.get('id')} in boundElements")
    for e in els:
        for be in e.get("boundElements") or []:
            tgt = by_id.get(be.get("id"))
            if tgt is None:
                err("boundElements → missing element", f"{e['type']} {e.get('id')} lists {be.get('id')!r}")
            elif be.get("type") == "text" and tgt.get("containerId") != e.get("id"):
                warn("boundElements mismatch", f"{e['type']} {e.get('id')} lists text {_q(tgt.get('text', ''))} bound elsewhere")
        if e.get("frameId") and e["frameId"] not in by_id:
            err("frameId → missing frame", f"{e['type']} {e.get('id')} → {e['frameId']!r}")
        if e.get("type") == "image" and e.get("fileId") not in files:
            err("image without file data", f"image at {_at(_box(e))} fileId {e.get('fileId')!r}")
    for t in [e for e in els if e.get("type") == "text"]:
        c = t.get("containerId")
        if c and c not in by_id:
            err("bound text without container", f"{_q(t.get('text', ''))} containerId {c!r}")
        elif c and t["id"] not in {x.get("id") for x in (by_id[c].get("boundElements") or [])}:
            warn("container doesn't list its text", f"{_q(t.get('text', ''))} in {by_id[c]['type']} {c}")

    # ---- bound text must fit its container -----------------------------------
    for t in texts:
        c = by_id.get(t.get("containerId"))
        if not c or c.get("type") not in ("rectangle", "ellipse", "diamond"):
            continue
        b = ink[t["id"]]
        need_w, need_h = b[2] - b[0], b[3] - b[1]
        mw, mh = _bound_text_max(c)
        if need_w > mw + 1 or need_h > mh + 1:
            spill = need_w > c.get("width", 0) + 2 or need_h > c.get("height", 0) + 2
            (err if spill else warn)("label overflows its box" if spill else "label fills its box edge to edge",
                                     f"{_q(t['text'])} needs {need_w:.0f}×{need_h:.0f}, {c['type']} at {_at(_box(c))} fits {mw:.0f}×{mh:.0f}")

    # ---- readability ------------------------------------------------------------
    for t in texts:
        if t.get("fontSize", 20) < 12:
            warn("text under 12px", f"{_q(t.get('text', ''))} {t.get('fontSize')}px")

    # ---- frames --------------------------------------------------------------------
    for e in diag:
        f = by_id.get(e.get("frameId"))
        if f and e.get("type") not in ("arrow", "line") and not _inside(ink.get(e["id"], _box(e)), _box(f)):
            warn("outside its frame (clipped)", f"{e['type']} {_q(e.get('text', e.get('id')))} vs frame at {_at(_box(f))}")

    # ---- floating arrows (only once the diagram uses bindings at all) -------------
    if any(a.get("startBinding") or a.get("endBinding") for a in arrows):
        for a in arrows:
            if not a.get("startBinding") and not a.get("endBinding") and not cd(a).get("free"):
                p = _pts(a)
                warn("floating arrow (no bindings)", f"{_at(p[0])}→{_at(p[-1])}")

    # ---- near-parallel arrows: a few px apart they read as one line, or as an
    # arrow that points at the wrong box -------------------------------------------
    segs = [(a["id"], p0, p1) for a in arrows for p0, p1 in zip(_pts(a), _pts(a)[1:])]
    close = set()
    for i, (ia, p, q) in enumerate(segs):
        ph, pv = abs(p[1] - q[1]) < 0.5, abs(p[0] - q[0]) < 0.5
        if ph == pv:
            continue
        for ib, s0, s1 in segs[i + 1:]:
            if ia == ib or (ia, ib) in close:
                continue
            if ph and abs(s0[1] - s1[1]) < 0.5:
                gap = abs(p[1] - s0[1])
                ov = min(max(p[0], q[0]), max(s0[0], s1[0])) - max(min(p[0], q[0]), min(s0[0], s1[0]))
            elif pv and abs(s0[0] - s1[0]) < 0.5:
                gap = abs(p[0] - s0[0])
                ov = min(max(p[1], q[1]), max(s0[1], s1[1])) - max(min(p[1], q[1]), min(s0[1], s1[1]))
            else:
                continue
            if 1 < gap < 12 and ov > 40:
                close.add((ia, ib))
                warn("arrows run close together", f"{gap:.0f}px apart for {ov:.0f}px near {_at(p)}")

    # ---- text vs text -------------------------------------------------------------
    for i, a in enumerate(texts):
        for b in texts[i + 1:]:
            if _overlap(ink[a["id"]], ink[b["id"]]):
                warn("text overlap", f"{_q(a['text'], 20)} ↔ {_q(b['text'], 20)} at {_at(ink[a['id']])}")

    # ---- arrows / lines through text (exact segment test, dashed too) ----------
    # hit box: the line box, 1px in from the advance edges; a stroke merely running along
    # its top/bottom edge only touches ascenders/descenders and is not reported
    hit = {k: (b[0] + 1, b[1], b[2] - 1, b[3]) for k, b in ink.items()}
    z = {e.get("id"): i for i, e in enumerate(raw)}           # z-order: later = on top
    masks = [(_box(e), z[e.get("id")]) for e in els if cd(e).get("mask")]
    lbox = {ar["id"]: _pts_box(ar) for ar in linear}
    for t in texts:
        tb = hit[t["id"]]
        # a white mask hides whatever is drawn BELOW it (not what is drawn on top)
        cover = max([zi for m, zi in masks if _inside(tb, m, tol=2)], default=-1) if cd(t).get("masked") else -1
        for ar in linear:
            own = t.get("containerId") == ar.get("id")
            if (ar["type"] == "line" and groups(ar) & groups(t)) or z[ar["id"]] < cover:
                continue
            if not _overlap(tb, lbox[ar["id"]], pad=-1):
                continue
            pts = _pts(ar)
            runs = [(p, q) for p, q in zip(pts, pts[1:]) if _seg_hits_box(p, q, tb, 6)]
            if own:
                # Excalidraw cuts its own line out under a bound label: centred on the run
                # that is the normal inline-label look; off-centre the line stabs into it
                cx, cy = (tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2
                off = [1 for p, q in runs
                       if (abs(p[1] - q[1]) < 0.5 and abs(p[1] - cy) > (tb[3] - tb[1]) * 0.25)
                       or (abs(p[0] - q[0]) < 0.5 and abs(p[0] - cx) > (tb[2] - tb[0]) * 0.25)
                       or (abs(p[1] - q[1]) >= 0.5 and abs(p[0] - q[0]) >= 0.5)]
                if off:
                    warn("arrow stabs its own label off-centre", f"{_q(t['text'])} at {_at(tb)}")
            elif runs:
                style = "" if ar.get("strokeStyle", "solid") == "solid" else ar["strokeStyle"] + " "
                warn(f"{style}{ar['type']} crosses text", f"{_q(t['text'])} at {_at(tb)}")

    # ---- arrowheads must not sit on/under text (labels, zone titles, notes) ----------
    for ar in arrows:
        pts = _pts(ar)
        ends = [(True, ar.get("endArrowhead", "arrow"))] + [(False, ar.get("startArrowhead"))]
        for at_end, head in ends:
            if not head or len(pts) < 2:
                continue
            hp = _head(pts, at_end)
            tip = hp[0]
            for t in texts:
                b = ink[t["id"]]
                if _inside((tip[0], tip[1], tip[0], tip[1]), b, tol=2) or any(
                        _seg_hits_box(p, q, hit[t["id"]], 3) for p, q in zip(hp, hp[1:])):
                    warn("arrowhead on text", f"{_q(t['text'])} at {_at(b)}, tip {_at(tip)}")

    # ---- a free label belongs next to its arrow (same innermost group) -------------
    members: dict[str, list] = {}
    for e in diag:
        for g in e.get("groupIds") or []:
            members.setdefault(g, []).append(e)
    for t in texts:
        if t.get("containerId"):
            continue
        for g in t.get("groupIds") or []:
            arr = [m for m in members.get(g, []) if m.get("type") == "arrow"]
            if len(arr) != 1:
                continue
            pts = _pts(arr[0])
            d = min((_box_seg_dist(ink[t["id"]], p, q) for p, q in zip(pts, pts[1:])), default=0)
            if d > 40:
                warn("label far from its arrow", f"{_q(t['text'])} {d:.0f}px off its arrow at {_at(ink[t['id']])}")
            break

    # ---- arrows crossing each other / sharing one line ------------------------------
    asegs = [(a, p, q) for a in arrows for p, q in zip(_pts(a), _pts(a)[1:])
             if math.hypot(q[0] - p[0], q[1] - p[1]) > 0.5]
    ends_of = {a["id"]: (_pts(a)[0], _pts(a)[-1]) for a in arrows}
    art = [o["box"] for o in objs if o["what"].startswith("icon")]
    xs, shared = [], {}
    for i, (a, p, q) in enumerate(asegs):
        for b, r, s_ in asegs[i + 1:]:
            if a is b:
                continue
            run, mid = _shared_run(p, q, r, s_)
            if run > 20:
                k = (a["id"], b["id"])
                if run > shared.get(k, (0,))[0]:
                    shared[k] = (run, mid)
                continue
            x = _seg_x(p, q, r, s_)
            if x is None:
                continue
            if any(math.hypot(x[0] - e[0], x[1] - e[1]) < 6 for e in ends_of[a["id"]] + ends_of[b["id"]]):
                continue  # arrows meeting at a shared port / end
            if any(bx[0] <= x[0] <= bx[2] and bx[1] <= x[1] <= bx[3] for bx in art):
                continue
            xs.append(x)
    if xs:
        more = " …" if len(xs) > 3 else ""
        warn("arrows cross", f"{len(xs)} crossing{'s' if len(xs) > 1 else ''} at "
             + ", ".join(_at(x) for x in xs[:3]) + more)
    for (ia, ib), (run, at) in shared.items():
        warn("arrows share a segment", f"{run:.0f}px on one line near {_at(at)} — reads as one arrow")

    # ---- an arrow cutting straight through a zone it neither starts nor ends in ------
    zones = [e for e in shapes if e["type"] == "rectangle" and e.get("strokeStyle") in ("dashed", "dotted")
             and e.get("width", 0) >= 120 and e.get("height", 0) >= 80]

    def _lane(zn):  # swimlanes: a row/column of equal-height (or equal-width) neighbours
        a = _box(zn)
        for o in zones:
            if o is zn:
                continue
            b = _box(o)
            if (abs(a[1] - b[1]) < 3 and abs(a[3] - b[3]) < 3 and min(abs(a[2] - b[0]), abs(b[2] - a[0])) < 80) or \
               (abs(a[0] - b[0]) < 3 and abs(a[2] - b[2]) < 3 and min(abs(a[3] - b[1]), abs(b[3] - a[1])) < 80):
                return True
        return False

    for zn in [zn for zn in zones if not _lane(zn)]:
        zb = _box(zn)
        title = next((t["text"] for t in sorted(texts, key=lambda t: (ink[t["id"]][1], ink[t["id"]][0]))
                      if _inside(ink[t["id"]], zb) and ink[t["id"]][1] - zb[1] < 50 and not t.get("containerId")), None)
        near = (zb[0] - 4, zb[1] - 4, zb[2] + 4, zb[3] + 4)
        for ar in arrows:
            pts = _pts(ar)
            if any(near[0] <= x <= near[2] and near[1] <= y <= near[3] for x, y in (pts[0], pts[-1])):
                continue
            if any(_seg_hits_box(p, q, _shrink(zb, 2), 10) for p, q in zip(pts, pts[1:])):
                warn("arrow cuts through a zone", f"{_q(title or 'zone')} at {_at(zb)}, arrow {_at(pts[0])}→{_at(pts[-1])}")

    # ---- shape / frame / boundary edges through text ------------------------------
    for t in texts:
        tb = hit[t["id"]]
        for sh in shapes:
            if sh.get("id") == t.get("containerId") or groups(sh) & groups(t):
                continue
            if _overlap(tb, _box(sh), pad=0) and any(_seg_hits_box(p, q, tb, 6) for p, q in _outline(sh)):
                style = "" if sh.get("strokeStyle", "solid") == "solid" else sh["strokeStyle"] + " "
                warn(f"{style}{sh['type']} edge crosses text", f"{_q(t['text'])} at {_at(tb)}")

    # ---- images & icons: on text, on each other, straddling a shape edge ----------
    for o in objs:
        ib = o["box"]
        for t in texts:
            if o["groups"] & groups(t):
                continue
            if _overlap(ib, ink[t["id"]], pad=0):
                warn(f"{o['what'].split()[0]} overlaps text", f"{o['what']} at {_at(ib)} ↔ {_q(t['text'])}")
            elif _overlap(ib, ink[t["id"]], pad=-4):
                warn(f"{o['what'].split()[0]} crowds text (<4px)", f"{o['what']} at {_at(ib)} ↔ {_q(t['text'])}")
        for sh in shapes:
            sb = _box(sh)
            if groups(sh) & o["groups"]:
                continue
            if _overlap(ib, sb) and not _inside(ib, sb) and not _inside(sb, ib):
                warn(f"{o['what'].split()[0]} straddles a shape edge", f"{o['what']} at {_at(ib)} vs {sh['type']} at {_at(sb)}")
    for i, a in enumerate(objs):
        for b in objs[i + 1:]:
            if _overlap(a["box"], b["box"]) and not (a["groups"] & b["groups"]):
                warn("images/icons overlap", f"{a['what']} at {_at(a['box'])} ↔ {b['what']} at {_at(b['box'])}")

    # ---- arrow passing through a box / image / icon it doesn't connect -------------
    for ar in arrows:
        pts = _pts(ar)
        ends = {(ar.get(k) or {}).get("elementId") for k in ("startBinding", "endBinding")}
        obstacles = [(_box(sh), _core(sh), f"a {sh['type']}", {sh.get("id")}) for sh in solid]
        obstacles += [(o["box"], _shrink(o["box"], 2), o["what"], o["ids"]) for o in objs]
        for b, core, what, ids in obstacles:
            if ids & ends:
                continue
            near = (b[0] - 4, b[1] - 4, b[2] + 4, b[3] + 4)
            if any(near[0] <= x <= near[2] and near[1] <= y <= near[3] for x, y in (pts[0], pts[-1])):
                continue  # starts/ends in or at it: a connection or a nested element
            if any(_seg_hits_box(p, q, core) for p, q in zip(pts, pts[1:])):
                warn(f"arrow passes through {what.split()[0] if what.startswith('icon') else what}",
                     f"{what} at {_at(b)}, arrow {_at(pts[0])}→{_at(pts[-1])}")

    for e in diag:
        if e.get("type") not in ("text", "image") and e.get("roughness", 0) != 0 and not e.get("groupIds"):
            warn("roughness ≠ 0", f"{e['type']} has roughness {e['roughness']} (style is 0)")
    return out


BUDGET_W, BUDGET_H = 2400, 1300   # one screen: what a reader takes in without panning


def is_sequence(data: dict) -> bool:
    """Lifelines: ≥2 long vertical lines starting at the same height."""
    tops = {}
    for e in data.get("elements", []):
        if e.get("type") != "line" or e.get("isDeleted") or len(e.get("points") or []) != 2:
            continue
        (x0, y0), (x1, y1) = _pts(e)
        if abs(x0 - x1) < 1 and abs(y1 - y0) >= 300:
            tops.setdefault(round(min(y0, y1) / 4), set()).add(round(x0))
    return any(len(xs) >= 2 for xs in tops.values())


def board_lint(data: dict) -> list[str]:
    """Board-level budget (kept out of lint() so element checks stay composable)."""
    x0, y0, x1, y1 = scene_bounds(data)
    w, h = x1 - x0, y1 - y0
    out = []
    if w > BUDGET_W or h > BUDGET_H:
        out.append(f"WARN over one-screen budget: {w:.0f}×{h:.0f} (max {BUDGET_W}×{BUDGET_H}) — "
                   "split by phase/path, mark details level=, shorten labels")
    if h > w and not is_sequence(data):
        out.append(f"WARN portrait board: {w:.0f}×{h:.0f} — lay it out left→right (landscape)")
    return out


# ================================================================ report ====
def scene_bounds(data: dict):
    xs, ys = [], []
    for e in data.get("elements", []):
        if e.get("isDeleted"):
            continue
        if e.get("type") in ("line", "arrow", "freedraw"):
            for x, y in _pts(e):
                xs.append(x); ys.append(y)
        else:
            b = _ink(e) if e.get("type") == "text" else _box(e)
            xs += [b[0], b[2]]; ys += [b[1], b[3]]
    if not xs:
        return (0, 0, 0, 0)
    return (min(xs), min(ys), max(xs), max(ys))


def summary(data: dict, png: dict | None = None) -> str:
    els = [e for e in data.get("elements", []) if not e.get("isDeleted")]
    x0, y0, x1, y1 = scene_bounds(data)
    w, h = x1 - x0, y1 - y0
    s = f"{len(els)} elements · canvas {w:.0f}×{h:.0f} at ({x0:.0f},{y0:.0f})"
    sizes = [e.get("fontSize", 20) for e in els if e.get("type") == "text"]
    if png:
        s += f" · png {png['w']}×{png['h']} @{png['scale']:g}×"
        if png.get("crop"):
            s += " of crop " + ",".join(f"{v:g}" for v in png["crop"])
    if max(w, h) > PREVIEW_PX and not (png and png.get("crop")):
        small = f" ({min(sizes):g}px text → ~{min(sizes) * PREVIEW_PX / max(w, h):.0f}px)" if sizes else ""
        s += (f" · preview will be downscaled ~{max(w, h) / PREVIEW_PX:.1f}×{small}; small text may be"
              " unreadable — use --crop x,y,w,h")
    return s


def compact(issues: list[str], limit: int = MAX_LINES - 1) -> list[str]:
    """Group 'SEV kind: detail' issues by kind: 'WARN text overlap ×7, e.g. a; b'."""
    groups: dict[tuple, list[str]] = {}
    for i in issues:
        sev, rest = i.split(" ", 1) if " " in i else ("WARN", i)
        kind, _, detail = rest.partition(": ")
        groups.setdefault((sev, kind), []).append(detail)
    order = sorted(groups, key=lambda k: k[0] != "ERROR")
    lines = []
    for sev, kind in order:
        ds = groups[(sev, kind)]
        if len(ds) == 1:
            lines.append(f"{sev} {kind}: {ds[0]}")
        else:
            uniq = list(dict.fromkeys(ds))
            ex = "; ".join(uniq[:2])
            lines.append(f"{sev} {kind} ×{len(ds)}, e.g. {ex}" + (" …" if len(uniq) > 2 else ""))
    limit = max(limit, 3)
    if len(lines) > limit:
        rest = lines[limit - 1:]
        lines = lines[: limit - 1] + [f"… +{len(rest)} more kinds ({sum(1 for l in rest if l.startswith('ERROR'))} ERROR) — run with --all"]
    return lines


def report(name: str, data: dict, issues: list[str], png: dict | None = None, full: bool = False,
           checks: list[str] | None = None) -> str:
    """One compact block per file: summary · check lines · lint lines · png."""
    lines = [f"── {name}: {summary(data, png)}"]
    if png and png.get("crop"):           # zoom: the block is just where to look
        lines.append(f"  png: {png['png']}")
        return "\n".join(lines)
    chk = list(dict.fromkeys(checks or []))
    if len(chk) > 8 and not full:
        chk = chk[:7] + [f"check: … +{len(chk) - 7} more"]
    lines += ["  " + c for c in chk]
    if issues:
        lines += ["  " + l for l in (issues if full else compact(issues, MAX_LINES - 1 - len(chk)))]
    else:
        lines.append("  lint: clean")
    if png:
        lines.append(f"  png: {png['png']}")
    return "\n".join(lines)


# ================================================================ render ====
HOST = "http://visualize.local/"
PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{margin:0;background:#fff} #root svg{display:block}
@font-face{font-family:"Helvetica";src:local("Helvetica"),local("Helvetica Neue"),
  url("fonts/Liberation/LiberationSans-Regular.woff2") format("woff2")}
</style></head><body><div id="root"></div>
<script>window.EXCALIDRAW_ASSET_PATH = "%s";
// What would Excalidraw change when it opens this file? (restoreElements = its import path)
window.vizRestore = (els) => {
  if (!window.restoreElements) return {repairs: [], restored: null};
  let r;
  try { r = window.restoreElements(els, null, {repairBindings: true}); }
  catch (e) { return {repairs: ["ERROR excalidraw rejects the scene: " + (e && e.message || e)], restored: null}; }
  const out = [], by = new Map(r.map(e => [e.id, e]));
  const ids = (l) => new Set((l || []).map(b => b.id));
  for (const e of els) {
    if (!e || e.isDeleted) continue;
    const g = by.get(e.id), tag = `${e.type} ${e.id}`;
    if (!g) { out.push(`ERROR excalidraw drops element: ${tag} (invalid/unknown type)`); continue; }
    if (g.isDeleted) out.push(`WARN excalidraw deletes element: ${tag} (empty or invalid)`);
    for (const k of ["startBinding", "endBinding"])
      if (e[k] && !g[k]) out.push(`WARN excalidraw drops binding: ${tag} ${k.slice(0, -7)} → ${e[k].elementId}` +
                                  (e.elbowed && !e[k].fixedPoint ? " (elbow arrows need fixedPoint)" : ""));
    if (e.containerId && !g.containerId) out.push(`WARN excalidraw unbinds text: ${tag}`);
    const a = ids(e.boundElements), b = ids(g.boundElements);
    for (const x of a) if (!b.has(x)) out.push(`WARN excalidraw drops boundElements entry: ${tag} → ${x}`);
    for (const x of b) if (!a.has(x)) out.push(`WARN excalidraw adds boundElements entry: ${tag} → ${x}`);
    if (e.points && g.points && e.points.length !== g.points.length)
      out.push(`WARN excalidraw re-routes ${e.elbowed ? "elbow " : ""}arrow: ${tag} ${e.points.length}→${g.points.length} points`);
    if (!e.points && e.type !== "text" && (Math.abs((g.width||0) - (e.width||0)) > 1 || Math.abs((g.height||0) - (e.height||0)) > 1))
      out.push(`WARN excalidraw resizes: ${tag} ${e.width}×${e.height} → ${g.width}×${g.height}`);
  }
  return {repairs: out, restored: r};
};
</script><script src="bundle.js"></script></body></html>""" % HOST

_RENDER_JS = """async ({d, crop, scale, embed, pad, target, maxScale}) => {
  const root = document.getElementById('root'); root.innerHTML = '';
  const els = d.elements || [], files = d.files || {};
  const {repairs, restored} = window.vizRestore(els);
  const live = (restored || els).filter(e => !e.isDeleted);
  if (!live.length) throw new Error('scene has no elements');
  const appState = {...(d.appState || {}), exportBackground: true, viewBackgroundColor: '#ffffff'};
  let bounds = window.getCommonBounds ? window.getCommonBounds(live) : null;
  if (bounds && !bounds.every(Number.isFinite)) bounds = null;
  if (crop && !bounds) throw new Error('--crop needs scene bounds (re-run setup.sh, check element geometry)');
  let vb = null;
  if (bounds) {
    const [x1, y1, x2, y2] = bounds;
    vb = crop ? [crop[0] - x1 + pad, crop[1] - y1 + pad, crop[2], crop[3]]
              : [0, 0, x2 - x1 + 2 * pad, y2 - y1 + 2 * pad];
  }
  const fit = (w, h) => Math.max(0.4, Math.min(maxScale, Math.round(target / Math.max(w, h) * 100) / 100));
  if (embed) {
    if (!vb) throw new Error('--embed needs scene bounds (re-run setup.sh, check element geometry)');
    const s = scale || fit(vb[2], vb[3]);
    const blob = await window.exportToBlob({elements: els, files, mimeType: 'image/png', exportPadding: pad,
      appState: {...appState, exportEmbedScene: true, exportScale: s}});
    const buf = new Uint8Array(await blob.arrayBuffer());
    let bin = ''; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
    return {repairs, bounds, scale: s, w: Math.round(vb[2] * s), h: Math.round(vb[3] * s), png: btoa(bin)};
  }
  const svg = await window.exportToSvg({elements: els, appState, files, exportPadding: pad});
  if (!vb) vb = (svg.getAttribute('viewBox') || '0 0 100 100').split(/[ ,]+/).map(Number);
  const s = scale || fit(vb[2], vb[3]);
  svg.setAttribute('viewBox', vb.join(' '));
  svg.setAttribute('width', vb[2] * s); svg.setAttribute('height', vb[3] * s);
  root.appendChild(svg);
  await Promise.all(Object.values(files).map(f => { const i = new Image(); i.src = f.dataURL; return i.decode().catch(() => 0); }));
  await document.fonts.ready;
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  return {repairs, bounds, scale: s, w: Math.round(vb[2] * s), h: Math.round(vb[3] * s)};
}"""


class RendererUnavailable(RuntimeError):
    pass


class Renderer:
    """One headless Chromium + one loaded Excalidraw page, reused for every render.

        with Renderer() as r:
            info = r.render(data, Path("a.png"))            # auto scale
            info = r.render(data, Path("zoom.png"), crop=(800, 200, 900, 500))
    """

    def __init__(self):
        self._pw = self._browser = self.page = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.close()

    def start(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise RendererUnavailable(f"playwright missing — run: bash {SKILL}/scripts/setup.sh")
        if not (RENDERER / "bundle.js").exists():
            raise RendererUnavailable(f"renderer not built — run: bash {SKILL}/scripts/setup.sh")
        self._pw = sync_playwright().start()
        kw = {}
        if os.environ.get("VISUALIZE_CHROME"):
            kw["executable_path"] = os.environ["VISUALIZE_CHROME"]
        try:
            self._browser = self._pw.chromium.launch(**kw)
        except Exception as ex:  # browser binary missing
            self.close()
            raise RendererUnavailable(f"chromium failed to start ({str(ex).splitlines()[0]}) — run: bash {SKILL}/scripts/setup.sh")
        self.page = self._browser.new_page(viewport={"width": 1600, "height": 1000})
        self.page.route(HOST + "**", self._serve)   # serve .renderer/ from memory: nothing written to disk
        self.page.goto(HOST + "index.html")
        self.page.wait_for_function("!!window.exportToSvg", timeout=30000)
        self.features = self.page.evaluate(
            "({blob: !!window.exportToBlob, restore: !!window.restoreElements, bounds: !!window.getCommonBounds})")
        return self

    def _serve(self, route):
        rel = unquote(route.request.url[len(HOST):].split("?")[0].split("#")[0])
        if rel in ("", "index.html"):
            return route.fulfill(body=PAGE, content_type="text/html; charset=utf-8")
        p = (RENDERER / rel).resolve()
        if RENDERER.resolve() in p.parents and p.is_file():
            ct = {".js": "application/javascript", ".woff2": "font/woff2"}.get(p.suffix)
            return route.fulfill(path=str(p), content_type=ct) if ct else route.fulfill(path=str(p))
        return route.fulfill(status=404, body="")

    def close(self):
        for x in (self._browser,):
            try:
                x and x.close()
            except Exception:
                pass
        if self._pw:
            try:
                self._pw.stop()
            except Exception:
                pass
        self._pw = self._browser = self.page = None

    def render(self, data: dict, out: Path, scale: float | None = None, crop=None, embed: bool = False) -> dict:
        """Write a PNG. Returns {png, w, h, scale, crop, repairs} — repairs are what
        Excalidraw's own import (restoreElements) would change, as lint-style lines."""
        need = [n for n, ok in (("exportToBlob", not embed or self.features["blob"]),
                                ("getCommonBounds", not crop or self.features["bounds"])) if not ok]
        if need:
            raise RendererUnavailable(f"renderer bundle lacks {', '.join(need)} — re-run: bash {SKILL}/scripts/setup.sh")
        if embed and crop:
            raise ValueError("--embed exports the whole scene; drop --crop")
        res = self.page.evaluate(_RENDER_JS, {
            "d": data, "crop": list(crop) if crop else None, "scale": scale, "embed": embed,
            "pad": EXPORT_PAD, "target": PREVIEW_PX, "maxScale": 3 if crop else 2})
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        if embed:
            out.write_bytes(base64.b64decode(res.pop("png")))
        else:
            self.page.locator("#root > svg").screenshot(path=str(out), animations="disabled")
        return {"png": str(out), "w": res["w"], "h": res["h"], "scale": res["scale"],
                "crop": list(crop) if crop else None, "repairs": res["repairs"]}


def render(src: Path, out: Path, scale: float | None = None, crop=None, embed: bool = False) -> Path:
    """Back-compat one-shot helper (starts and stops its own browser)."""
    data = json.loads(Path(src).read_text(encoding="utf-8"))
    try:
        with Renderer() as r:
            r.render(data, out, scale, crop, embed)
    except RendererUnavailable as ex:
        sys.exit(str(ex))
    return out


def parse_crop(s: str | None):
    if not s:
        return None
    try:
        v = [float(p) for p in s.replace(" ", "").split(",")]
        assert len(v) == 4 and v[2] > 0 and v[3] > 0
        return v
    except (ValueError, AssertionError):
        raise argparse.ArgumentTypeError("--crop wants x,y,w,h in scene coords, e.g. 800,200,900,500")


CROP_DIR = Path(tempfile.gettempdir()) / "visualize-crops"


def png_path(src: Path, output: Path | None, crop) -> Path:
    """Full previews sit next to the .excalidraw; zoom crops never touch the
    diagrams folder — they go to a temp dir (printed in the report)."""
    if output:
        return output
    if crop:
        tag = "_".join(f"{v:g}" for v in crop)
        return CROP_DIR / f"{Path(src).stem}.crop-{tag}.png"
    return Path(src).with_suffix(".png")


def process(paths: list[Path], no_png=False, output=None, scale=None, crop=None, embed=False, full=False,
            checks: dict | None = None) -> int:
    """Lint (+ render, sharing one browser) each file and print one compact block per
    file. checks maps a path to the build script's 'check:' lines. Returns #ERRORs."""
    errors = 0
    loaded = []
    for p in paths:
        try:
            loaded.append((p, json.loads(Path(p).read_text(encoding="utf-8"))))
        except (OSError, ValueError) as ex:
            print(f"── {p}: ERROR cannot read: {ex}")
            errors += 1
    r = None
    if (not no_png or crop) and loaded:
        try:
            r = Renderer().start()
        except RendererUnavailable as ex:
            print(f"(no png: {ex})")
    try:
        for p, data in loaded:
            chk = (checks or {}).get(str(p), [])
            issues = [] if crop else lint(data) + board_lint(data)
            info = None
            if r:
                try:
                    info = r.render(data, png_path(Path(p), output, crop), scale, crop, embed)
                    if not crop:
                        issues += info["repairs"]
                except Exception as ex:  # one bad file shouldn't kill the batch
                    issues.append(f"ERROR render failed: {str(ex).splitlines()[0][:200]}")
            errors += sum(1 for i in issues if i.startswith("ERROR"))
            errors += sum(1 for c in dict.fromkeys(chk) if c.startswith("check: ERROR"))
            print(report(str(p), data, issues, info, full, chk))
    finally:
        if r:
            r.close()
    return errors


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("input", type=Path, nargs="+")
    ap.add_argument("-o", "--output", type=Path, help="png path (single input only)")
    ap.add_argument("--scale", type=float, help="px per scene unit (default: auto, long edge ~1600 px)")
    ap.add_argument("--no-png", action="store_true", help="lint only, no browser")
    ap.add_argument("--crop", type=parse_crop, help="x,y,w,h scene region → zoomed PNG in a temp dir (no lint)")
    ap.add_argument("--embed", action="store_true", help="embed the scene in the PNG (Excalidraw re-opens it)")
    ap.add_argument("--all", action="store_true", help="print every issue instead of the grouped summary")
    a = ap.parse_args()
    if a.output and len(a.input) > 1:
        ap.error("-o works with a single input")
    n = process(a.input, a.no_png, a.output, a.scale, a.crop, a.embed, a.all)
    sys.exit(1 if n else 0)


if __name__ == "__main__":
    main()
