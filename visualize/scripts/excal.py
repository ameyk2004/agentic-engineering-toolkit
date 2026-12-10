"""excal.py — build Excalidraw diagrams in a clean, hand-drawn whiteboard style.

Pure stdlib. Import it from a small build script, place things on a 20px grid,
call doc.save("path.excalidraw"). The style rules (stroke 2, roughness 0,
rounded boxes, free-floating labels, Excalifont, green/red outcomes, orange
section titles) are baked into the helpers so every diagram looks the same.

    import sys; sys.path.insert(0, "<skill>/scripts")
    from excal import *

    d = Doc()
    seq = Sequence(d, x=0, y=0, title="Login", participants=["Browser", "API", "DB"])
    seq.msg("Browser", "API", "POST /login", sub="{ email, password }")
    seq.msg("API", "DB", "SELECT user WHERE email=?")
    seq.msg("DB", "API", "row")
    seq.msg("API", "Browser", "200 OK + Set-Cookie", tone="ok")
    seq.finish()
    d.save("login.excalidraw")
"""

from __future__ import annotations

import json
import math
import random
import re
import string
import time
from pathlib import Path

# ---------------------------------------------------------------- palette ----
INK = "#1e1e1e"        # default stroke + text
OK = "#2f9e44"         # success / exists / valid
ERR = "#e03131"        # failure / missing / warning
SECTION = "#f08c00"    # section titles (CHECKOUT, REFUND), one environment card
BLUE = "#1971c2"       # client / browser / app environment, highlights
PURPLE = "#be4bdb"     # rare third accent
MUTED = "#868e96"      # secondary notes, "optional"
GRAY = "#495057"

TONES = {None: INK, "ink": INK, "ok": OK, "err": ERR, "warn": SECTION,
         "blue": BLUE, "muted": MUTED, "purple": PURPLE}

# Excalidraw font ids
HAND = 5      # Excalifont — almost all text
SANS = 2      # Helvetica — environment card headers
MONO = 3      # Cascadia — code, payloads, storage contents

GRID = 20


def snap(v: float) -> float:
    return round(v / GRID) * GRID


# ------------------------------------------------------- text measurement ----
_METRICS_PATH = Path(__file__).resolve().parent / "metrics.json"
_METRICS: dict | None = None


def _metrics() -> dict:
    """Real per-glyph advances (em units) from metrics.json, written by the
    renderer setup. {} when the file is missing or unreadable."""
    global _METRICS
    if _METRICS is None:
        try:
            data = json.loads(_METRICS_PATH.read_text(encoding="utf-8"))
            _METRICS = {int(k): v for k, v in (data.get("fonts") or {}).items()}
        except (OSError, ValueError, AttributeError):
            _METRICS = {}
    return _METRICS


def text_size(text: str, size: float, font: int = HAND) -> tuple[float, float]:
    """Rendered size of (multi-line) text. Uses the real font metrics in
    metrics.json when present, else a per-character heuristic."""
    lines = text.split("\n")
    m = _metrics().get(font)
    if m and m.get("adv"):
        adv, default = m["adv"], m.get("default", 0.6)
        w = max(sum(adv.get(ch, default) for ch in l) for l in lines) * size
        return w, len(lines) * size * m.get("lineHeight", 1.25)
    if font == MONO:
        per = 0.6
        w = max(len(l) for l in lines) * size * per
    else:
        def lw(l: str) -> float:
            total = 0.0
            for ch in l:
                if ch.isupper() or ch.isdigit():
                    total += 0.66
                elif ch in "il.,:;'|!":
                    total += 0.32
                elif ch == " ":
                    total += 0.35
                else:
                    total += 0.56
            return total * size
        w = max(lw(l) for l in lines)
    h = len(lines) * size * 1.25
    return w, h


# ------------------------------------------------------------- the doc ----
def _rid(n: int = 21) -> str:
    return "".join(random.choice(string.ascii_letters + string.digits + "_-") for _ in range(n))


_B62 = string.digits + string.ascii_uppercase + string.ascii_lowercase


def _frac_index(i: int) -> str:
    """Valid, ordered fractional indices: a0..az, b00..bzz, c000.."""
    if i < 62:
        return "a" + _B62[i]
    i -= 62
    if i < 62 ** 2:
        return "b" + _B62[i // 62] + _B62[i % 62]
    i -= 62 ** 2
    return "c" + _B62[i // 3844] + _B62[(i // 62) % 62] + _B62[i % 62]


# --------------------------------------------------------------- bindings ----
# Excalidraw 0.18 keeps an arrow attached to a shape through
#   arrow.startBinding/endBinding = {"elementId", "focus", "gap"}  and
#   shape.boundElements += {"id": arrow_id, "type": "arrow"}.
# When the shape moves, the editor re-aims the arrow end using `focus` (where the
# line would cross the shape's diagonals) and keeps it `gap` px off the outline.
# focus_distance() is a port of its determineFocusDistance(), so an arrow we
# write lands exactly where the editor would put it — nothing jumps on first move.
BINDABLE = ("rectangle", "ellipse", "diamond", "image", "text", "frame")


def _seg_intersect(p1, p2, p3, p4):
    a1, b1 = p2[1] - p1[1], p1[0] - p2[0]
    a2, b2 = p4[1] - p3[1], p3[0] - p4[0]
    det = a1 * b2 - a2 * b1
    if det == 0:
        return None
    c1 = a1 * p1[0] + b1 * p1[1]
    c2 = a2 * p3[0] + b2 * p3[1]
    x, y = (c1 * b2 - c2 * b1) / det, (a1 * c2 - a2 * c1) / det
    eps = 1e-6
    for (ax, ay), (bx, by) in ((p1, p2), (p3, p4)):
        if not (min(ax, bx) - eps <= x <= max(ax, bx) + eps and min(ay, by) - eps <= y <= max(ay, by) + eps):
            return None
    return (x, y)


def focus_distance(el: dict, a, b) -> float:
    """Excalidraw's focus for an arrow whose end point is b and previous point is a."""
    x, y, w, h = el["x"], el["y"], el["width"], el["height"]
    c = (x + w / 2, y + h / 2)
    if abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9:
        return 0.0
    v1 = (b[0] - a[0], b[1] - a[1])
    v2 = (b[0] - c[0], b[1] - c[1])
    cross = v1[0] * v2[1] - v2[0] * v1[1]
    sign = -((cross > 0) - (cross < 0))
    ln = math.hypot(*v1)
    reach = max(w * 2, h * 2)
    far = (b[0] + v1[0] / ln * reach, b[1] + v1[1] / ln * reach)
    if el["type"] == "diamond":
        inter = [((x + w / 2, y - h), (x + w / 2, y + h * 2)), ((x - w, y + h / 2), (x + w * 2, y + h / 2))]
        axes = [h, w]
    else:
        inter = [((x - w, y - h), (x + w * 2, y + h * 2)), ((x + w * 2, y - h), (x - w, y + h * 2))]
        axes = [math.hypot(w, h)] * 2
    pts = [p for p in (_seg_intersect(b, far, *s) for s in inter) if p]
    pts.sort(key=lambda p: (p[0] - b[0]) ** 2 + (p[1] - b[1]) ** 2)
    vals = [sign * math.hypot(p[0] - c[0], p[1] - c[1]) / (axes[i] / 2) for i, p in enumerate(pts)]
    vals.sort(key=abs)
    return vals[0] if vals else 0.0


def _gap_to(el: dict, p) -> float:
    x0, y0, x1, y1 = el["x"], el["y"], el["x"] + el["width"], el["y"] + el["height"]
    dx = max(x0 - p[0], 0, p[0] - x1)
    dy = max(y0 - p[1], 0, p[1] - y1)
    return max(1.0, math.hypot(dx, dy))


def bind_arrow(arrow: dict, start: dict | None, end: dict | None) -> dict:
    """Attach an arrow's ends to shapes (either may be None). Works on the
    arrow's current points; call it after the points are final."""
    pts = [(arrow["x"] + px, arrow["y"] + py) for px, py in arrow["points"]]
    for key, el, edge, adj in (("startBinding", start, pts[0], pts[1]),
                               ("endBinding", end, pts[-1], pts[-2])):
        if not el or el.get("type") not in BINDABLE:
            continue
        arrow[key] = {"elementId": el["id"], "focus": round(focus_distance(el, adj, edge), 4),
                      "gap": round(_gap_to(el, edge), 2)}
        be = el.get("boundElements") or []
        if not any(b["id"] == arrow["id"] for b in be):
            be.append({"id": arrow["id"], "type": "arrow"})
        el["boundElements"] = be
    return arrow


def _pair(mask: dict, text: dict) -> None:
    """Give a white label mask and its text a shared innermost group, so moving
    the text in Excalidraw carries the mask along."""
    gid = _rid()
    outer = list(text.get("groupIds") or [])
    text["groupIds"] = [gid] + outer
    mask["groupIds"] = [gid] + outer


def group(elements: list[dict], gid: str | None = None) -> str:
    """Put elements in one (outermost) group so they move as one in Excalidraw."""
    gid = gid or _rid()
    for e in elements:
        e["groupIds"] = list(e.get("groupIds") or []) + [gid]
    return gid


class Doc:
    def __init__(self) -> None:
        self.elements: list[dict] = []
        self.files: dict[str, dict] = {}

    # ---- raw element factory ----
    def _base(self, type_: str, x: float, y: float, w: float, h: float, **kw) -> dict:
        el = {
            "id": _rid(), "type": type_, "x": x, "y": y, "width": w, "height": h,
            "angle": 0, "strokeColor": INK, "backgroundColor": "transparent",
            "fillStyle": "solid", "strokeWidth": 2, "strokeStyle": "solid",
            "roughness": 0, "opacity": 100, "groupIds": [], "frameId": None,
            "roundness": None, "seed": random.randint(1, 2**31 - 1),
            "version": 1, "versionNonce": random.randint(1, 2**31 - 1),
            "isDeleted": False, "boundElements": None,
            "updated": int(time.time() * 1000), "link": None, "locked": False,
        }
        el.update(kw)
        self.elements.append(el)
        return el

    # ---- primitives ----
    def text(self, x, y, s, size=20, color=INK, font=HAND, align="left", tone=None, **kw) -> dict:
        """Free-floating text (not bound to any shape or arrow)."""
        if tone:
            color = TONES[tone]
        w, h = text_size(s, size, font)
        if align == "center":
            x = x - w / 2
        elif align == "right":
            x = x - w
        return self._base("text", x, y, w, h, strokeColor=color, text=s, originalText=s,
                          fontSize=size, fontFamily=font, textAlign=align,
                          verticalAlign="top", containerId=None, autoResize=True,
                          lineHeight=1.25, strokeWidth=1, **kw)

    def rect(self, x, y, w, h, color=INK, width=2, dashed=False, fill=None, rounded=True, **kw) -> dict:
        return self._base("rectangle", x, y, w, h, strokeColor=color, strokeWidth=width,
                          strokeStyle="dashed" if dashed else "solid",
                          backgroundColor=fill or "transparent",
                          roundness={"type": 3} if rounded else None, **kw)

    def ellipse(self, x, y, w, h, color=INK, width=2, dashed=False, **kw) -> dict:
        return self._base("ellipse", x, y, w, h, strokeColor=color, strokeWidth=width,
                          strokeStyle="dashed" if dashed else "solid", **kw)

    def diamond(self, x, y, w, h, color=INK, **kw) -> dict:
        return self._base("diamond", x, y, w, h, strokeColor=color,
                          roundness={"type": 2}, **kw)

    def _poly(self, type_, pts, color=INK, width=2, dashed=False, dotted=False, curved=None, **kw):
        x0, y0 = pts[0]
        rel = [[px - x0, py - y0] for px, py in pts]
        xs = [p[0] for p in rel]
        ys = [p[1] for p in rel]
        if curved is None:
            curved = len(pts) == 2  # straight segments use type 2 like the originals
        style = "dotted" if dotted else ("dashed" if dashed else "solid")
        return self._base(type_, x0, y0, max(xs) - min(xs), max(ys) - min(ys),
                          strokeColor=color, strokeWidth=width, strokeStyle=style,
                          roundness={"type": 2} if curved else None, points=rel,
                          lastCommittedPoint=None, startBinding=None, endBinding=None, **kw)

    def line(self, *pts, color=INK, width=2, dashed=False, dotted=False, **kw) -> dict:
        return self._poly("line", list(pts), color, width, dashed, dotted, polygon=False, **kw)

    def arrow(self, *pts, color=INK, width=2, dashed=False, dotted=False, both=False, tone=None, **kw) -> dict:
        if tone:
            color = TONES[tone]
        return self._poly("arrow", list(pts), color, width, dashed, dotted,
                          startArrowhead="arrow" if both else None, endArrowhead="arrow",
                          elbowed=False, **kw)

    # ---- composites ----
    def box(self, x, y, label="", w=200, h=80, color=INK, size=20, font=HAND, dashed=False,
            label_color=None, tone=None) -> "Box":
        """Rounded box with centered bound label — services, components, steps."""
        if tone:
            color = TONES[tone]
        if label:
            tw, th = text_size(label, size, font)
            nlines = label.count("\n") + 1
            w = max(w, snap(tw + 60))
            h = max(h, snap(th + (40 if nlines <= 2 else 56)))
        r = self.rect(x, y, w, h, color=color, dashed=dashed)
        if label:
            tw, th = text_size(label, size, font)
            t = self._base("text", x + (w - tw) / 2, y + (h - th) / 2, tw, th,
                           strokeColor=label_color or INK, text=label, originalText=label,
                           fontSize=size, fontFamily=font, textAlign="center",
                           verticalAlign="middle", containerId=r["id"], autoResize=True,
                           lineHeight=1.25, strokeWidth=1)
            r["boundElements"] = [{"type": "text", "id": t["id"]}]
        return Box(x, y, w, h, r)

    def frame(self, x, y, w, h, title=None, title_align="left", title_size=None, tone=None,
              real=False) -> "Box":
        """Section container: big rounded rect with a title.

        title_align="center" → sequence-diagram style ("Checkout", size 28)
        title_align="left"   → scenario / flow style ("Scenario", size 32)
        tone="warn"          → orange caps section header ("CHECKOUT", size 36)
        real=True            → a native Excalidraw frame instead (gray outline, the
                               title as its small sans name above it; everything drawn
                               inside it becomes a child at save time, so it can be
                               moved / exported as one slide). Off by default: the
                               plain frame keeps the hand-drawn title.
        """
        if real:
            f = self._base("frame", x, y, w, h, name=title or None, strokeColor="#bbb",
                           strokeWidth=2, roundness=None)
            return Box(x, y, w, h, f)
        r = self.rect(x, y, w, h)
        if title:
            if tone == "warn":
                size = title_size or 36
                self.text(x + 40, y + 40, title, size=size, color=SECTION)
            elif title_align == "center":
                self.text(x + w / 2, y + 20, title, size=title_size or 28, align="center")
            else:
                self.text(x + 40, y + 40, title, size=title_size or 32)
        return Box(x, y, w, h, r)

    def card(self, x, y, w, header, body="", h=None, tone="blue", body_size=12) -> "Box":
        """Environment card: thin colored outline, sans header, dashed divider,
        monospace contents. Use for a browser/device/app and what it holds."""
        color = TONES[tone]
        bw, bh = text_size(body, body_size, MONO) if body else (0, 0)
        hw, _ = text_size(header, 16, SANS)
        w = max(w, snap(bw + 40), snap(hw + 48))
        h = h or snap(44 + 14 + bh + 40)
        r = self.rect(x, y, w, h, color=color, width=1)
        self.text(x + 16, y + 14, header, size=16, color=color, font=SANS)
        self.line((x, y + 44), (x + w, y + 44), color=color, width=1, dashed=True)
        if body:
            self.text(x + 16, y + 58, body, size=body_size, font=MONO)
        return Box(x, y, w, h, r)   # .el = the outline, so connect() binds to the card

    def panel(self, x, y, title, body="", w=None, tone=None, size=20, body_size=14) -> "Box":
        """Component box with a hand-font title on top and a monospace body under it
        ("Sync service" + what it stores / does). Auto-sized; the parts are grouped
        and Box.el is the outline, so connect() binds to it like a box()."""
        color = TONES[tone]
        tw, th = text_size(title, size)
        bw, bh = text_size(body, body_size, MONO) if body else (0, 0)
        w = max(w or 0, snap(max(tw, bw) + 60))
        h = snap(20 + th + (24 + bh if body else 0) + 30)
        start = len(self.elements)
        r = self.rect(x, y, w, h, color=color)
        self.text(x + w / 2, y + 20, title, size=size, align="center", color=color)
        if body:
            self.text(x + 30, y + 20 + th + 24, body, size=body_size, font=MONO)
        group(self.elements[start:])
        return Box(x, y, w, h, r)

    def code(self, x, y, body, size=14, dark=False, pad=16) -> "Box":
        """Payload / snippet block. dark=True mimics the pasted dark screenshots."""
        tw, th = text_size(body, size, MONO)
        w, h = snap(tw + pad * 2 + 10), snap(th + pad * 2)
        if dark:
            self.rect(x, y, w, h, color="#1e1e1e", fill="#1e1e1e", width=1, rounded=False)
            self.text(x + pad, y + pad, body, size=size, font=MONO, color="#e9ecef")
        else:
            self.rect(x, y, w, h, color=GRAY, width=1)
            self.text(x + pad, y + pad, body, size=size, font=MONO)
        return Box(x, y, w, h, None)

    def persona(self, x, y, name=None, sub=None, hat=True, tone=None) -> "Box":
        """Stick figure (with hat). ~57x112, name centered below. tone="err" draws
        it red — the attacker."""
        color = TONES[tone]
        gid = _rid()
        parts = [
            ("ellipse", 6.42, 4.35, 39.3, 36.18, None),
            ("line", 23.88, 40.53, None, None, [[0, 0], [-1.93, 43.86]]),
            ("line", 22.22, 85.35, None, None, [[0, 0], [17.36, 26.75]]),
            ("line", 22.12, 84.16, None, None, [[0, 0], [-17.3, 24.02]]),
            ("line", 7.09, 48.84, None, None, [[0, 0], [14.76, 15.36]]),
            ("line", 23.15, 64.31, None, None, [[0, 0], [26.38, -13.26]]),
        ]
        if hat:
            parts += [("line", 0.0, 7.52, None, None, [[0, 0], [56.47, 11.49]]),
                      ("rect", 12.63, 0.0, 33.8, 11.66, None)]
        for kind, px, py, w, h, pts in parts:
            if kind == "ellipse":
                self.ellipse(x + px, y + py, w, h, color=color, groupIds=[gid])
            elif kind == "rect":
                self.rect(x + px, y + py, w, h, color=color, fill="#ffffff", rounded=False, groupIds=[gid])
            else:
                self.line((x + px, y + py), (x + px + pts[1][0], y + py + pts[1][1]),
                          color=color, groupIds=[gid])
        cx = x + 28
        yy = y + 130
        if name:
            self.text(cx, yy, name, size=20, align="center", color=color)
            yy += 40
        if sub:
            self.text(cx, yy, sub, size=20, align="center", color=color)
        return Box(x, y, 57, 112, None)

    def boundary(self, x, y, w, h, label=None, tone="muted") -> "Box":
        """Dashed region for a trust / network / deploy boundary
        (VPC, browser, 'third party', k8s namespace). Label top-left, small."""
        color = TONES[tone]
        r = self.rect(x, y, w, h, color=color, width=1, dashed=True)
        if label:
            self.text(x + 16, y + 12, label, size=16, color=color)
        return Box(x, y, w, h, r)

    def cylinder(self, x, y, w, h, color=INK, cap=24, width=2) -> tuple[dict, list[dict]]:
        """Bare cylinder outline (side lines + two ellipses) plus a transparent,
        bindable rectangle over its bbox — arrows bind to that hitbox, since the
        outline itself is several pieces. Returns (hitbox, parts); not grouped."""
        parts = [
            self.line((x, y + cap / 2), (x, y + h - cap / 2), color=color, width=width),
            self.line((x + w, y + cap / 2), (x + w, y + h - cap / 2), color=color, width=width),
            self.ellipse(x, y + h - cap, w, cap, color=color, width=width),  # bottom first (behind)
            self.ellipse(x, y, w, cap, color=color, width=width),
        ]
        hit = self.rect(x, y, w, h, color="transparent", width=1, rounded=False,
                        customData={"hitbox": True})
        return hit, parts + [hit]

    _SCHEMA_RE = re.compile(r"(\b(PK|SK|CK|FK|GSI\d*|LSI\d*|TTL|IDX|INDEX|KEY|UNIQUE)\b|[:=→·{}\[\]]|\w_\w)")

    def store(self, x, y, label, w=160, h=100, tone=None, size=16, schema=None) -> "Box":
        """Database / cache / bucket: a cylinder. The name (hand font) is centered;
        `schema` (PK/GSI/TTL lines) goes below it in monospace and the cylinder
        grows to hold it. Without schema=, trailing label lines that look like
        schema (PK, TTL, key: value, a · b, snake_case) are treated as schema;
        anything else ("(primary)") stays part of the name. Grouped; the returned
        Box.el is a bindable hitbox, so connect() attaches arrows to it."""
        color = TONES[tone]
        e = 24
        if schema is None and "\n" in label:
            lines = label.split("\n")
            k = next((i for i, l in enumerate(lines) if i > 0 and self._SCHEMA_RE.search(l)), None)
            if k is not None:
                label, schema = "\n".join(lines[:k]), "\n".join(lines[k:])
        nw, nh = text_size(label, size, HAND)
        sw, sh = text_size(schema, size - 2, MONO) if schema else (0, 0)
        ch = nh + (sh + 6 if schema else 0)      # content height
        w = max(w, snap(max(nw, sw) + 48))
        h = max(h, snap(ch + 2 * e + 12))
        start = len(self.elements)
        self.cylinder(x, y, w, h, color=color, cap=e)
        # content sits between the top cap and the front arc of the bottom cap
        top = y + e + (h - 2 * e - ch) / 2 + (2 if schema else 4)
        self.text(x + w / 2, top, label, size=size, align="center")
        if schema:
            self.text(x + w / 2 - sw / 2, top + nh + 6, schema, size=size - 2, font=MONO)
        group(self.elements[start:])
        hit = next(el for el in self.elements[start:] if (el.get("customData") or {}).get("hitbox"))
        return Box(x, y, w, h, hit)

    def queue(self, x, y, label, w=200, h=60, tone=None, size=16) -> "Box":
        """Queue / topic / stream: box with slot dividers on the right, label
        inside on the left (so arrows on either side stay clear of it). Grouped;
        Box.el is the bindable outline."""
        color = TONES[tone]
        slots = 3 * 18
        if label:
            tw, th = text_size(label, size)
            w = max(w, snap(tw + slots + 40))
            h = max(h, snap(th + 28))
        start = len(self.elements)
        r = self.rect(x, y, w, h, color=color, rounded=False)
        for i in (1, 2, 3):
            xx = x + w - i * 18
            self.line((xx, y), (xx, y + h), color=color, width=1)
        if label:
            self.text(x + (w - slots) / 2, y + (h - th) / 2, label, size=size, align="center")
        group(self.elements[start:])
        return Box(x, y, w, h, r)

    def decision(self, x, y, label, w=None, h=None, tone=None) -> "Box":
        """If/else diamond for L5 forensic zooms. Label inside, auto-sized."""
        color = TONES[tone]
        tw, th = text_size(label, 16)
        w = w or snap(tw * 1.5 + 60)
        h = h or snap(max(th * 2.4 + 40, 100))
        dm = self.diamond(x, y, w, h, color=color)
        t = self._base("text", x + (w - tw) / 2, y + (h - th) / 2, tw, th,
                       strokeColor=INK, text=label, originalText=label,
                       fontSize=16, fontFamily=HAND, textAlign="center",
                       verticalAlign="middle", containerId=dm["id"], autoResize=True,
                       lineHeight=1.25, strokeWidth=1)
        dm["boundElements"] = [{"type": "text", "id": t["id"]}]
        return Box(x, y, w, h, dm)

    # Brand colors for the bundled monochrome simple-icons logos.
    LOGO_COLORS = {
        "googlechrome": "#4285F4", "google": "#4285F4", "apple": "#000000",
        "github": "#181717", "gitlab": "#FC6D26",
        "go": "#00ADD8", "python": "#3776AB", "react": "#61DAFB",
        "jsonwebtokens": "#d63aff", "openid": "#F78C40", "okta": "#007DC1",
        "auth0": "#EB5424", "android": "#34A853", "safari": "#0FB5EE",
        "firefox": "#FF7139", "redis": "#FF4438", "postgresql": "#4169E1",
        "letsencrypt": "#003A70",
    }

    def logo(self, name, x, y, size=48, label=None, label_size=16, color=None) -> "Box":
        """Embed a logo from references/logos/<name>.svg (or any svg/png path) as a
        real image element. Monochrome simple-icons get their brand color (override
        with color=, or color="ink"). Label is centered underneath.

            d.logo("googlechrome", 100, 100, size=56, label="Chrome")
            d.logo("/path/to/custom.png", ...)   # user-supplied logos work too
        """
        path = Path(name)
        if not path.suffix:
            path = Path(__file__).resolve().parent.parent / "references" / "logos" / f"{name}.svg"
        data = path.read_bytes()
        if path.suffix == ".svg":
            text = data.decode("utf-8")
            key = path.stem
            fill = color or self.LOGO_COLORS.get(key)
            if fill and "fill=" not in text.split(">", 1)[0]:
                fill = TONES.get(fill, fill) if fill in TONES else fill
                text = text.replace("<svg ", f'<svg fill="{fill}" ', 1)
            data = text.encode("utf-8")
            mime = "image/svg+xml"
        else:
            mime = "image/png"
        import base64, hashlib
        file_id = hashlib.sha1(data).hexdigest()[:40]
        if file_id not in self.files:
            self.files[file_id] = {
                "mimeType": mime, "id": file_id,
                "dataURL": f"data:{mime};base64," + base64.b64encode(data).decode(),
                "created": int(time.time() * 1000),
            }
        el = self._base("image", x, y, size, size, strokeColor="transparent",
                        fileId=file_id, status="saved", scale=[1, 1], crop=None)
        if label:
            self.text(x + size / 2, y + size + 10, label, size=label_size, align="center")
        return Box(x, y, size, size, el)

    def image(self, path, x, y, w, h) -> "Box":
        """Embed a PNG/JPEG/SVG file at an explicit size (UI screenshots, assets)."""
        import base64, hashlib
        path = Path(path)
        data = path.read_bytes()
        mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                "svg": "image/svg+xml"}[path.suffix.lower().lstrip(".")]
        file_id = hashlib.sha1(data).hexdigest()[:40]
        if file_id not in self.files:
            self.files[file_id] = {"mimeType": mime, "id": file_id,
                                   "dataURL": f"data:{mime};base64," + base64.b64encode(data).decode(),
                                   "created": int(time.time() * 1000)}
        el = self._base("image", x, y, w, h, strokeColor="transparent", fileId=file_id,
                        status="saved", scale=[1, 1], crop=None)
        return Box(x, y, w, h, el)

    def note(self, x, y, s, size=16, tone=None) -> dict:
        """Side annotation — free text, no box. Keep it terse."""
        return self.text(x, y, s, size=size, tone=tone)

    def access_matrix(self, x, y, actors, stores, edges, col_gap=440, row_gap=150,
                      store_gap=60, lane_w=320):
        """Lay out a who-touches-which-table map with ORTHOGONAL lane routing, so a
        dense bipartite graph stays readable instead of a diagonal tangle.

        actors: ["authorize λ", ...]  — drawn as a left column of boxes.
        stores: [("auth-flows", "PK flow_id\nTTL 10 min"), ...] — a right column of
                cylinders (name + schema).
        edges:  [(actor_i, store_j, "CreateFlow · GetFlowByCode", tone), ...]
                indices into actors/stores; tone optional. Each edge is a short
                right-step out of the actor, down a shared vertical lane, then into
                the store's left edge — no two edges share a segment confusingly.
        Returns (actor_boxes, store_boxes).
        """
        ab, sb = [], []
        ay = y
        for n in actors:
            ab.append(self.box(x, ay, n, w=220, h=70))
            ay += row_gap
        sx = x + 220 + lane_w
        sy = y
        for name, schema in stores:
            label = name + ("\n" + schema if schema else "")
            box = self.store(sx, sy, label, w=300)
            sb.append(box)
            sy += box.h + store_gap
        # One vertical lane per actor; each actor's rows leave its box at slightly
        # different heights so their horizontal legs never coincide, and each label
        # sits on its own leg next to the box rather than in the shared lane.
        n_actor = len(actors)
        from collections import defaultdict
        by_actor = defaultdict(list)
        for e in edges:
            by_actor[e[0]].append(e)
        for ai, es in by_actor.items():
            a = ab[ai]
            lane_x = x + 220 + 40 + (lane_w - 80) * (ai + 1) / (n_actor + 1)
            k = len(es)
            for j, (_, si, *rest) in enumerate(es):
                label = rest[0] if rest else None
                tone = rest[1] if len(rest) > 1 else None
                st = sb[si]
                # stagger exit heights within the box so sibling legs are distinct
                y_out = a.y + 18 + (a.h - 36) * (j + 1) / (k + 1)
                y_in = st.y + 22
                self.arrow((a.right, y_out), (lane_x, y_out), (lane_x, y_in), (st.x, y_in),
                           tone=tone)
                if label:
                    # label sits on the DOWN leg, at the store's own height, so siblings
                    # separate by where they land rather than bunching at the box
                    lw, lh = text_size(label, 13)
                    ly = (y_out + y_in) / 2 - 10
                    lx = max(a.right + 16, lane_x - lw - 12) if st.x > lane_x else lane_x + 12
                    m = self.rect(lx - 6, ly - 4, lw + 12, lh + 8, color="transparent",
                                  fill="#ffffff", width=1, rounded=False, customData={"mask": True})
                    t = self.text(lx, ly, label, size=13, tone=tone)
                    t["customData"] = {"masked": True}
                    _pair(m, t)
        return ab, sb

    _PORT_SIDES = ("top", "right", "bottom", "left")

    @staticmethod
    def _port(bx: "Box", side: str):
        return {"top": (bx.cx, bx.y), "bottom": (bx.cx, bx.bottom),
                "left": (bx.x, bx.cy), "right": (bx.right, bx.cy)}[side]

    @staticmethod
    def _facing(bx: "Box", other: "Box") -> str:
        dx, dy = other.cx - bx.cx, other.cy - bx.cy
        if abs(dx) >= abs(dy):
            return "right" if dx > 0 else "left"
        return "bottom" if dy > 0 else "top"

    def connect(self, a: "Box", b: "Box", label=None, via=None, tone=None, dashed=False,
                label_size=16, label_side="above", both=False, gap=10, async_=False,
                from_side=None, to_side=None, bind=True) -> dict:
        """Arrow between two boxes, edge to edge, always orthogonal unless asked.

        via=None   → straight when the boxes overlap side by side / stacked (aimed at
                     the target's centre line), otherwise one elbow that enters the
                     target on the side facing the source — no diagonals
        via="h"    → elbow: go horizontal first, then vertical
        via="v"    → elbow: go vertical first, then horizontal
        via="diag" → straight diagonal fan (persona → cards)
        from_side / to_side = "top" | "right" | "bottom" | "left" pin the ports to
                     those side centres (the other end faces the first if omitted).
        bind=True  → both ends are bound to the boxes' shapes, so the arrow follows
                     them when they're moved in Excalidraw.
        """
        if from_side or to_side:
            s1 = from_side or self._facing(a, b)
            s2 = to_side or self._facing(b, a)
            p1, p2 = self._port(a, s1), self._port(b, s2)
            h1, h2 = s1 in ("left", "right"), s2 in ("left", "right")
            if h1 and h2:
                if abs(p1[1] - p2[1]) < 1:
                    pts = [p1, p2]
                else:
                    mx = (p1[0] + p2[0]) / 2 if s1 != s2 else (
                        max(p1[0], p2[0]) + 40 if s1 == "right" else min(p1[0], p2[0]) - 40)
                    pts = [p1, (mx, p1[1]), (mx, p2[1]), p2]
            elif not h1 and not h2:
                if abs(p1[0] - p2[0]) < 1:
                    pts = [p1, p2]
                else:
                    my = (p1[1] + p2[1]) / 2 if s1 != s2 else (
                        max(p1[1], p2[1]) + 40 if s1 == "bottom" else min(p1[1], p2[1]) - 40)
                    pts = [p1, (p1[0], my), (p2[0], my), p2]
            elif h1:
                pts = [p1, (p2[0], p1[1]), p2]
            else:
                pts = [p1, (p1[0], p2[1]), p2]
        else:
            side_by_side = a.y < b.cy < a.bottom or b.y < a.cy < b.bottom
            stacked = a.x < b.cx < a.right or b.x < a.cx < b.right
            if via is None and not side_by_side and not stacked:
                # one elbow that enters the target on the side facing the source;
                # leaving through a's top/bottom keeps clear of a's straight
                # left/right arrows (and vice versa for stacked layouts)
                via = "v" if abs(b.cx - a.cx) >= abs(b.cy - a.cy) else "h"
            if via is None and side_by_side:
                yy = b.cy if a.y < b.cy < a.bottom else a.cy
                pts = [(a.right, yy), (b.x, yy)] if b.cx > a.cx else [(a.x, yy), (b.right, yy)]
            elif via is None:  # stacked
                xx = b.cx if a.x < b.cx < a.right else a.cx
                pts = [(xx, a.bottom), (xx, b.y)] if b.cy > a.cy else [(xx, a.y), (xx, b.bottom)]
            elif via == "diag":  # diagonal fan-out like the persona → cards arrows
                p1 = (a.right if b.cx > a.cx else a.x, a.cy)
                p2 = (b.x if b.cx > a.cx else b.right, b.cy)
                g = gap if b.cx > a.cx else -gap
                pts = [(p1[0] + g, p1[1]), (p2[0] - g, p2[1])]
            elif via == "h":
                p1 = (a.right if b.cx > a.cx else a.x, a.cy)
                p3 = (b.cx, b.y if b.cy > a.cy else b.bottom)
                pts = [p1, (p3[0], p1[1]), p3]
            else:
                p1 = (a.cx, a.bottom if b.cy > a.cy else a.y)
                p3 = (b.x if b.cx > a.cx else b.right, b.cy)
                pts = [p1, (p1[0], p3[1]), p3]
        arr = self.arrow(*pts, tone=tone, dashed=dashed or async_, both=both,
                         curved=False if len(pts) > 2 else None)
        if bind:
            bind_arrow(arr, a.el, b.el)
        if label:
            seg = 1 if len(pts) == 4 else 0   # Z-shape: label the middle leg
            (x1, y1), (x2, y2) = pts[seg], pts[seg + 1]
            if len(pts) == 3 and abs(x1 - x2) < 1:  # vertical first leg: label next to it
                self.text(x1 + 16, (y1 + y2) / 2 - 10, label, size=label_size, tone=tone)
            elif abs(y1 - y2) < 1:
                ly = y1 - 40 if label_side == "above" else y1 + 12
                self.text((x1 + x2) / 2, ly, label, size=label_size, align="center", tone=tone)
            elif abs(x1 - x2) < 1:
                self.text(x1 + 16, (y1 + y2) / 2 - 10, label, size=label_size, tone=tone)
            else:  # diagonal: label beside the midpoint, on the side away from the target
                mx, my = (x1 + x2) / 2, (y1 + y2) / 2
                lw, lh = text_size(label, label_size)
                down = (x2 - x1) * (y2 - y1) > 0          # ↘ or ↖ on screen
                # above the line: up-right of mid for ↘, up-left for ↗; below: the mirror
                above = (mx + 10 if down else mx - 10 - lw, my - lh - 10)
                below = (mx - 10 - lw if down else mx + 10, my + 10)
                # the target's centre is on the side the line would run on into it
                b_above = b.cy < y1 + (y2 - y1) / (x2 - x1) * (b.cx - x1)
                order = [below, above] if b_above else [above, below]

                def hits(p):  # overlap area of a label at p with either box
                    return sum(max(0, min(p[0] + lw, k.right) - max(p[0], k.x)) *
                               max(0, min(p[1] + lh, k.bottom) - max(p[1], k.y)) for k in (a, b))
                lx, ly = min(order, key=hits)             # ties keep the away-from-target side
                self.text(lx, ly, label, size=label_size, tone=tone)
        return arr

    # ---- output ----
    def bounds(self):
        xs, ys = [], []
        for e in self.elements:
            if e["type"] in ("line", "arrow"):
                for px, py in e["points"]:
                    xs.append(e["x"] + px); ys.append(e["y"] + py)
            else:
                xs += [e["x"], e["x"] + e["width"]]; ys += [e["y"], e["y"] + e["height"]]
        return min(xs), min(ys), max(xs), max(ys)

    def _adopt_frame_children(self) -> None:
        """Native frames own the elements drawn fully inside them (frameId), and
        sit right after their children in z-order, the way Excalidraw keeps them."""
        frames = [e for e in self.elements if e["type"] == "frame"]
        if not frames:
            return
        for f in frames:
            fx0, fy0, fx1, fy1 = f["x"], f["y"], f["x"] + f["width"], f["y"] + f["height"]
            kids = []
            for e in self.elements:
                if e["type"] == "frame" or e.get("frameId"):
                    continue
                if e.get("points"):
                    xs = [e["x"] + px for px, _ in e["points"]]
                    ys = [e["y"] + py for _, py in e["points"]]
                    b = (min(xs), min(ys), max(xs), max(ys))
                else:
                    b = (e["x"], e["y"], e["x"] + e["width"], e["y"] + e["height"])
                if fx0 <= b[0] and fy0 <= b[1] and b[2] <= fx1 and b[3] <= fy1:
                    e["frameId"] = f["id"]
                    kids.append(e)
            # bound text follows its container's frame
            ids = {e["id"] for e in kids}
            for e in self.elements:
                if e.get("containerId") in ids and not e.get("frameId"):
                    e["frameId"] = f["id"]
            self.elements.remove(f)
            last = max((i for i, e in enumerate(self.elements) if e.get("frameId") == f["id"]), default=-1)
            self.elements.insert(last + 1, f)

    def to_dict(self) -> dict:
        self._adopt_frame_children()
        for i, e in enumerate(self.elements):
            e["index"] = _frac_index(i)
        return {
            "type": "excalidraw", "version": 2, "source": "claude-code/visualize",
            "elements": self.elements,
            "appState": {"gridSize": 20, "gridStep": 5, "gridModeEnabled": False,
                         "viewBackgroundColor": "#ffffff"},
            "files": self.files,
        }

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=1), encoding="utf-8")
        print(f"wrote {p}  ({len(self.elements)} elements)")
        return p


class Box:
    def __init__(self, x, y, w, h, el):
        self.x, self.y, self.w, self.h, self.el = x, y, w, h, el

    @property
    def cx(self): return self.x + self.w / 2

    @property
    def cy(self): return self.y + self.h / 2

    @property
    def right(self): return self.x + self.w

    @property
    def bottom(self): return self.y + self.h


def out(name: str) -> str:
    """Save path for a build script: the first CLI argument when one is given,
    else diagrams/<name>.excalidraw (Doc.save creates the folder).

        d.save(out("login"))    # python3 login.py → diagrams/login.excalidraw
    """
    import sys
    if len(sys.argv) > 1:
        return sys.argv[1]
    return f"diagrams/{name[:-11] if name.endswith('.excalidraw') else name}.excalidraw"


# ------------------------------------------------------- sequence helper ----
class Sequence:
    """Sequence diagram in the house style:
    framed, centered title, 200x80 participant boxes, plain vertical lifelines,
    straight arrows, labels floating above (sub-lines below), outcome colors.

    Calls are recorded and laid out at finish() (call it last), so with
    gap="auto" each pair of neighbouring lifelines gets the room its widest
    label / sub / note / side text needs (300–640px), and the frame hugs its
    content. gap=<px> spaces lifelines evenly; left_margin / right_margin=<px>
    pin frame-edge → outer box. Reading .col or .cursor before finish() fixes
    the layout from the calls made so far. finish() returns the frame Box, so a
    second frame goes beside it: Sequence(d, box.right + 80, box.y, "… (2/2)", …).
    """
    MIN_GAP, MAX_GAP = 300, 640
    PAD = 80   # frame edge ↔ outer participant box when the margins fit content

    def __init__(self, doc: Doc, x=0, y=0, title=None, participants=(), gap="auto",
                 left_margin=None, right_margin=None, box_w=200, box_h=80):
        self.d = doc
        self._pre = {e["id"] for e in doc.elements}   # drawn before us: not ours to frame
        self._block = None
        self.x, self.y = x, y
        self.title = title
        self.gap = gap
        self.left_margin, self.right_margin = left_margin, right_margin
        self.box_w, self.box_h = box_w, box_h
        # A participant is "Name", ("Name", tone) or ("Name", tone, logo). tone="err"
        # draws the attacker's box and lifeline red; logo renders above the box.
        self.names, self.ptone, self.plogo = [], {}, {}
        for p in participants:
            p = p if isinstance(p, tuple) else (p,)
            self.names.append(p[0])
            self.ptone[p[0]] = p[1] if len(p) > 1 else None
            if len(p) > 2:
                self.plogo[p[0]] = p[2]
        # logos sit above the boxes; drop the band so they never touch the title
        self.top = y + (130 if self.plogo else 80)
        self._ops = []                          # recorded calls, replayed by _layout()
        self._col = None
        self._cursor = self.top + box_h + 80    # first arrow y

    # ---- recorded API (drawn at finish) ----
    def _call(self, name, kw):
        kw = {k: v for k, v in kw.items() if k not in ("self", "__class__")}
        for k in ("frm", "to", "who"):
            if k in kw and kw[k] not in self.ptone:
                raise KeyError(f"{kw[k]!r} is not a participant; have {self.names}")
        if self._ops is None:
            getattr(self, "_" + name)(**kw)
        else:
            self._ops.append((name, kw))
        return self

    def msg(self, frm, to, label, sub=None, tone=None, label_tone=None, dashed=False,
            note=None, note_tone=None, size=20):
        """Arrow frm→to at the current row. label above, sub (headers/body) below,
        note = condition text to the right of the receiving side ('IF cache hit').
        tone="err" turns the arrow red too (failure paths must pop); "ok" colors
        only the label. Responses are solid by default — use ret() (dashed) when
        the diagram should tell calls and replies apart."""
        return self._call("msg", locals())

    def ret(self, frm, to, label, **kw):
        """Response / return arrow: same as msg() but dashed."""
        kw.setdefault("dashed", True)
        return self.msg(frm, to, label, **kw)

    def side(self, who, text, side="left", arrow_to=None, tone=None, size=18, mono=None):
        """Local work at a participant (e.g. 'cart ↓ priceCart()').
        side='left' places the block left of the lifeline. arrow_to adds a short
        down-arrow and a second line of text below it; mono=None sets that line in
        monospace when it looks like code or values (=, (), [], {}, snake_case, a.b)."""
        return self._call("side", locals())

    def begin_block(self, label, tone="muted"):
        """Open an if/else or alt region: a dashed box drawn around every row added
        until end_block(). Label top-left ("IF cookie exists", "ELSE", "RETRY").
        Nestable is not supported; close one before opening the next."""
        return self._call("begin_block", locals())

    def end_block(self, pad_bottom=10):
        return self._call("end_block", locals())

    def divider(self, text, tone="warn"):
        """Phase label across the diagram (e.g. 'PHASE 2 — refresh')."""
        return self._call("divider", locals())

    def space(self, h=40):
        return self._call("space", locals())

    @property
    def col(self):
        self._layout()
        return self._col

    @property
    def cursor(self):
        self._layout()
        return self._cursor

    @cursor.setter
    def cursor(self, v):
        self._layout()
        self._cursor = v

    def _lx(self, who):
        return self.col[who]

    # ---- measuring ----
    @staticmethod
    def _bounds(els):
        """(x0, y0, x1, y1) of elements, polylines by their points."""
        xs, ys = [], []
        for e in els:
            if e.get("points"):
                xs += [e["x"] + p[0] for p in e["points"]]; ys += [e["y"] + p[1] for p in e["points"]]
            else:
                xs += [e["x"], e["x"] + e["width"]]; ys += [e["y"], e["y"] + e["height"]]
        return (min(xs), min(ys), max(xs), max(ys)) if xs else None

    def _box_w(self, name):  # what Doc.box() will make of it
        return max(self.box_w, snap(text_size(name, 20)[0] + 60))

    @staticmethod
    def _sub_style(sub):
        return (16 if "\n" in sub else 18), (MONO if sub.lstrip().startswith(("{", "[")) else HAND)

    _CODE = re.compile(r"[=(){}\[\]]|\w_\w|\w\.\w")

    def _side_style(self, arrow_to, size, mono):
        if arrow_to and (mono or (mono is None and self._CODE.search(arrow_to))):
            return MONO, size - 2
        return HAND, size

    def _demands(self, name, kw):
        """Room one recorded call needs, as (i, j, px): lifelines i and j at least
        px apart; i = -1: px between the frame edge and the first lifeline."""
        ix, last = self.names.index, len(self.names) - 1
        if name == "msg":
            i, j = sorted((ix(kw["frm"]), ix(kw["to"])))
            if i == j:  # self call: loop + label right of the lifeline
                if i < last:
                    yield i, i + 1, 76 + text_size(kw["label"], 16)[0] + 24
                return
            w = text_size(kw["label"], kw["size"])[0]
            if kw["sub"]:
                ss, sf = self._sub_style(kw["sub"])
                w = max(w, text_size(kw["sub"], ss, sf)[0])
            yield i, j, w + 60
            if kw["note"] and j < last:
                yield j, j + 1, 40 + text_size(kw["note"], 18)[0] + 24
        elif name == "side":
            i = ix(kw["who"])
            font2, size2 = self._side_style(kw["arrow_to"], kw["size"], kw["mono"])
            w = max(text_size(kw["text"], kw["size"])[0],
                    text_size(kw["arrow_to"], size2, font2)[0] if kw["arrow_to"] else 0)
            if kw["side"] == "left":
                yield (i - 1, i, 40 + w + 24) if i > 0 else (-1, 0, 40 + w + 30)
            elif i < last:
                yield i, i + 1, 40 + w + 24

    def _layout(self):
        """Fix the lifeline x's from the calls recorded so far, draw the
        participant boxes, then replay the calls. Runs once."""
        if self._ops is None:
            return
        ops, self._ops = self._ops, None
        names = self.names
        bw = {n: self._box_w(n) for n in names}
        left = self.PAD + bw[names[0]] / 2
        need = sorted((d for name, kw in ops for d in self._demands(name, kw)),
                      key=lambda d: d[1] - d[0])   # short spans first
        for i, _, px in need:
            if i < 0:
                left = max(left, px)
        if self.gap == "auto":
            gaps = [max(self.MIN_GAP, (bw[a] + bw[b]) / 2 + 60) for a, b in zip(names, names[1:])]
            for i, j, px in need:
                short = px - sum(gaps[i:j]) if i >= 0 else 0
                if short > 0:  # widen every gap the span covers, evenly, up to MAX_GAP
                    for g in range(i, j):
                        gaps[g] = max(gaps[g], min(self.MAX_GAP, gaps[g] + short / (j - i)))
            gaps = [GRID * math.ceil(g / GRID) for g in gaps]
        else:
            gaps = [self.gap] * (len(names) - 1)
        if self.left_margin is not None:
            left = self.left_margin + self.box_w / 2
        cx = self.x + GRID * math.ceil(left / GRID)
        self._col = {}
        for i, n in enumerate(names):
            self._col[n] = cx
            cx += gaps[i] if i < len(gaps) else 0
            self.d.box(self._col[n] - bw[n] / 2, self.top, n, w=bw[n], h=self.box_h,
                       tone=self.ptone[n], label_color=TONES[self.ptone[n]])
            if n in self.plogo:
                self.d.logo(self.plogo[n], self._col[n] - 22, self.top - 60, size=44)
        for name, kw in ops:
            getattr(self, "_" + name)(**kw)

    # ---- drawing (rows) ----
    def _next(self, bottom):
        """Advance to the next row: its label starts 20px below `bottom`."""
        self._cursor = 10 * math.ceil((bottom + 54) / 10)

    def _room(self, who, x, side="right"):
        """Free px from x to the neighbouring lifeline (24px clear); None at the edge."""
        i = self.names.index(who)
        if side == "right":
            return None if i == len(self.names) - 1 else self._col[self.names[i + 1]] - 24 - x
        return None if i == 0 else x - self._col[self.names[i - 1]] - 24

    @staticmethod
    def _wrap(text, size, font, room, max_lines=3):
        """Greedy word wrap to room px; None if a word is wider or it needs > max_lines."""
        if room is None or text_size(text, size, font)[0] <= room:
            return text
        lines = []
        for para in text.split("\n"):
            cur = ""
            for word in para.split(" "):
                cand = f"{cur} {word}" if cur else word
                if text_size(cand, size, font)[0] <= room:
                    cur = cand
                elif not cur or text_size(word, size, font)[0] > room:
                    return None
                else:
                    lines.append(cur)
                    cur = word
            lines.append(cur)
        return "\n".join(lines) if len(lines) <= max_lines else None

    def _note(self, who, y, note, tone):
        """Condition text right of the receiving lifeline, centred on the arrow.
        Wrapped to fit before the next lifeline; if it can't, moved past the last
        lifeline, where no arrow runs. Returns its bottom."""
        x = self._col[who] + 40
        fit = self._wrap(note, 18, HAND, self._room(who, x))
        if fit is None:
            x = self._col[self.names[-1]] + 40
        else:
            note = fit
        h = text_size(note, 18)[1]
        self.d.text(x, y - h / 2, note, size=18, tone=tone)
        return y + h / 2

    def _msg(self, frm, to, label, sub, tone, label_tone, dashed, note, note_tone, size):
        y = self._cursor
        x1, x2 = self._col[frm], self._col[to]
        lt = label_tone or tone
        if frm == to:  # self call: small loop to the right, label beside it
            self.d.arrow((x1, y), (x1 + 60, y), (x1 + 60, y + 30), (x1 + 4, y + 30),
                         tone=tone, curved=False)
            text = self._wrap(label, 16, HAND, self._room(frm, x1 + 76)) or label
            t = self.d.text(x1 + 76, y + 4, text, size=16, tone=lt)
            return self._next(max(y + 36, t["y"] + t["height"]))
        mid = (x1 + x2) / 2
        if any(min(x1, x2) < c < max(x1, x2) for c in self._col.values()):
            # the arrow jumps over other lifelines: white patch behind the label
            lw, lh = text_size(label, size)
            m = self.d.rect(mid - lw / 2 - 8, y - 38, lw + 16, lh + 8, color="transparent",
                            fill="#ffffff", width=1, rounded=False, customData={"mask": True})
            t = self.d.text(mid, y - 34, label, size=size, align="center", tone=lt)
            t["customData"] = {"masked": True}
            _pair(m, t)
        else:
            self.d.text(mid, y - 34, label, size=size, align="center", tone=lt)
        self.d.arrow((x1, y), (x2, y), tone=None if tone in (None, "ok") else tone,
                     dashed=dashed)
        bottom = y + 6
        if sub:
            ss, sf = self._sub_style(sub)
            t = self.d.text(mid, y + 12, sub, size=ss, align="center", font=sf)
            bottom = t["y"] + t["height"]
        if note:
            bottom = max(bottom, self._note(frm if x1 > x2 else to, y, note, note_tone))
        self._next(bottom)

    def _side(self, who, text, side, arrow_to, tone, size, mono):
        x = self._col[who]
        y = self._cursor - 34
        font2, size2 = self._side_style(arrow_to, size, mono)
        room = self._room(who, x - 40 if side == "left" else x + 40, side)
        text = self._wrap(text, size, HAND, room) or text
        arrow_to = arrow_to and (self._wrap(arrow_to, size2, font2, room) or arrow_to)
        w, h = text_size(text, size)
        w2, h2 = text_size(arrow_to, size2, font2) if arrow_to else (0, 0)
        tx = x - 40 - max(w, w2) if side == "left" else x + 40
        self.d.text(tx, y, text, size=size, tone=tone)
        yy = y + h + 8
        if arrow_to:
            self.d.arrow((tx + 40, yy), (tx + 40, yy + 40))
            self.d.text(tx, yy + 50, arrow_to, size=size2, font=font2, tone=tone)
            yy += 50 + h2
        self._next(yy)

    def _edges(self):
        """x range the block boxes and divider lines span."""
        last = self.names[-1]
        return self.x + 30, self._col[last] + self._box_w(last) / 2 + 30

    def _begin_block(self, label, tone):
        y0 = self._cursor - 36           # 18px below the previous row
        self._block = (y0, label, TONES[tone], len(self.d.elements))
        self._cursor = 10 * math.ceil((y0 + 70) / 10)   # label, then the first row

    def _end_block(self, pad_bottom):
        y0, label, color, start = self._block
        xl, xr = self._edges()
        y1 = self._cursor - 38 + pad_bottom
        inner = self._bounds(self.d.elements[start:])
        if inner:  # grow to hold every note / side text drawn inside
            xl, xr = min(xl, inner[0] - 20), max(xr, inner[2] + 24)
            y1 = inner[3] + 6 + pad_bottom
        r = self.d.rect(xl, y0, xr - xl, y1 - y0, color=color, width=1, dashed=True,
                        customData={"mask": False})
        # behind everything drawn inside it
        self.d.elements.remove(r)
        self.d.elements.insert(0, r)
        first = self._col[self.names[0]]
        lw = text_size(label, 16)[0]
        lx = xl + 12 if xl + 12 + lw <= first - 12 else first + 12   # don't cross a lifeline
        self.d.text(lx, y0 + 6, label, size=16, color=color)
        self._block = None
        self._next(y1 + 4)

    def _divider(self, text, tone):
        ty = self._cursor - 34
        xl, xr = self._edges()
        first = self._col[self.names[0]]
        tx = xl if xl + text_size(text, 18)[0] <= first - 16 else first + 16
        self.d.line((xl, ty + 30), (xr, ty + 30), color=MUTED, width=1, dashed=True)
        self.d.text(tx, ty, text, size=18, tone=tone)
        self._next(ty + 34)

    def _space(self, h):
        self._cursor += h

    def finish(self) -> Box:
        self._layout()
        bottom = self._cursor
        ours = self._bounds([e for e in self.d.elements if e["id"] not in self._pre])
        # Lifelines go to the FRONT of the element list so every label, sub-line,
        # side note and divider inside the frame renders above them; any text a
        # lifeline passes through then gets a white mask behind it.
        lines = []
        for n in self.names:
            ln = self.d.line((self._col[n], self.top + self.box_h + 20), (self._col[n], bottom),
                             color=TONES[self.ptone.get(n)])
            self.d.elements.remove(ln)
            lines.append(ln)
        for i, ln in enumerate(lines):
            self.d.elements.insert(i, ln)
        cols = list(self._col.values())
        y0, y1 = self.top + self.box_h + 20, bottom
        masked = []
        for e in list(self.d.elements):
            if e["type"] != "text" or e.get("containerId") or e["id"] in self._pre:
                continue
            tx0, ty0 = e["x"], e["y"]
            tx1, ty1 = tx0 + e["width"], ty0 + e["height"]
            if ty1 < y0 or ty0 > y1:
                continue
            if any(tx0 - 4 < c < tx1 + 4 for c in cols):
                masked.append(e)
        for e in masked:
            m = self.d.rect(e["x"] - 6, e["y"] - 4, e["width"] + 12, e["height"] + 8,
                            color="transparent", fill="#ffffff", width=1, rounded=False,
                            customData={"mask": True})
            self.d.elements.remove(m)
            self.d.elements.insert(self.d.elements.index(e), m)
            e["customData"] = {"masked": True}
            _pair(m, e)
        # frame: PAD (or right_margin) past the last box, and 40px past whatever
        # sticks out further (notes, side text, blocks); grows left only if needed
        last = self.names[-1]
        x0 = self.x
        x1 = self._col[last] + (self._box_w(last) / 2 + self.PAD if self.right_margin is None
                                else self.box_w / 2 + self.right_margin)
        y1 = bottom + 30
        if ours:
            x0 = min(x0, GRID * math.floor((ours[0] - 30) / GRID))
            x1, y1 = max(x1, ours[2] + 40), max(y1, ours[3] + 40)
        if self.title:
            x1 = max(x1, x0 + text_size(self.title, 28)[0] + 80)
        w, h = GRID * math.ceil((x1 - x0) / GRID), GRID * math.ceil((y1 - self.y) / GRID)
        f = self.d.frame(x0, self.y, w, h, self.title, title_align="center")
        # draw the frame first so it sits behind everything
        self.d.elements.remove(f.el)
        self.d.elements.insert(0, f.el)
        if self.title:
            t = self.d.elements.pop()
            self.d.elements.insert(1, t)
        return f


# ---------------------------------------------------- excalidraw libraries ----
class Library:
    """Load a community/user .excalidrawlib and stamp items onto a Doc.

        lib = Library("<skill>/references/libraries/stick-people.excalidrawlib")
        lib.names()                       # ['Stick man talking', ...]
        lib.place(d, "Stick man talking", x=100, y=200, height=120)

    Items keep their own colors/strokes (they're drawn assets, not boxes), get
    fresh ids and one group id so they move as a unit in Excalidraw."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.items: list[tuple[str, list[dict]]] = []
        if "libraryItems" in data:  # v2
            for it in data["libraryItems"]:
                self.items.append((it.get("name") or f"item-{len(self.items)}", it["elements"]))
        else:  # v1: library = [[elements], ...]
            for i, els in enumerate(data.get("library", [])):
                self.items.append((f"item-{i}", els))

    def names(self) -> list[str]:
        return [n for n, _ in self.items]

    def _get(self, name) -> list[dict]:
        if isinstance(name, int):
            return self.items[name][1]
        for n, els in self.items:
            if n.strip().lower() == str(name).strip().lower():
                return els
        raise KeyError(f"{name!r} not in {self.path.name}; have {self.names()}")

    def size(self, name) -> tuple[float, float]:
        els = [e for e in self._get(name) if not e.get("isDeleted")]
        xs, ys = [], []
        for e in els:
            if e.get("points"):
                # a polyline's extent is its points only: x + width double-counts
                # when the first point isn't the leftmost/topmost one
                xs += [e["x"] + p[0] for p in e["points"]]; ys += [e["y"] + p[1] for p in e["points"]]
            else:
                xs += [e["x"], e["x"] + e.get("width", 0)]; ys += [e["y"], e["y"] + e.get("height", 0)]
        return max(xs) - min(xs), max(ys) - min(ys)

    def place(self, doc: Doc, name, x, y, scale=None, width=None, height=None,
              label=None, label_size=20) -> Box:
        src = [e for e in self._get(name) if not e.get("isDeleted")]
        w0, h0 = self.size(name)
        if width:
            scale = width / w0
        elif height:
            scale = height / h0
        scale = scale or 1.0
        x0 = min((e["x"] + (min((p[0] for p in e["points"]), default=0) if e.get("points") else 0)) for e in src)
        y0 = min((e["y"] + (min((p[1] for p in e["points"]), default=0) if e.get("points") else 0)) for e in src)
        gid = _rid()
        for e in src:
            c = json.loads(json.dumps(e))
            c["id"] = _rid()
            c["seed"] = random.randint(1, 2**31 - 1)
            c["versionNonce"] = random.randint(1, 2**31 - 1)
            c["x"] = x + (c["x"] - x0) * scale
            c["y"] = y + (c["y"] - y0) * scale
            c["width"] = c.get("width", 0) * scale
            c["height"] = c.get("height", 0) * scale
            if c.get("points"):
                c["points"] = [[px * scale, py * scale] for px, py in c["points"]]
            if c.get("fontSize"):
                c["fontSize"] = c["fontSize"] * scale
            c["groupIds"] = [gid]
            # bound text/containers keep ids that no longer exist; detach
            c["boundElements"] = None
            c["containerId"] = None
            if "startBinding" in c: c["startBinding"] = None
            if "endBinding" in c: c["endBinding"] = None
            c["frameId"] = None
            doc.elements.append(c)
        bw, bh = w0 * scale, h0 * scale
        if label:
            doc.text(x + bw / 2, y + bh + 16, label, size=label_size, align="center")
        return Box(x, y, bw, bh, None)


__all__ = ["Library", "Doc", "Box", "Sequence", "out", "snap", "text_size", "bind_arrow", "group",
           "INK", "OK", "ERR", "SECTION", "BLUE", "PURPLE", "MUTED", "GRAY", "HAND", "SANS", "MONO",
           "GRID"]
