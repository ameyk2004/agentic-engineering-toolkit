"""flow.py — behavior-first flow diagrams.

A flow diagram explains WHAT HAPPENS: the initiating event, the decisions and
which path each outcome takes, the records that get written (table + fields),
the artifacts that move between components (a cookie issued ≠ a cookie stored
≠ the session row it points at), and the outcomes. This module makes you build
that model first, checks it for behavioral holes, and only then lays it out and
draws it. Coordinates are never hand-placed.

    from flow import Flow
    f = Flow("Place order", direction="down")
    f.lane("web", "Web app"); f.lane("api", "Orders API"); f.lane("db", "Postgres")
    f.start("click", "Customer clicks Pay", lane="web")
    f.action("post", "POST /orders\n{ cart_id, Idempotency-Key }", lane="web")
    f.decision("stock", "all items in stock?", lane="api")
    f.data("ord", "write", "orders", lane="db",
           fields=["order_id = uuid", "cart_id", "status = PENDING", "idem_key UNIQUE"])
    f.artifact("rcpt", "order receipt", lane="web", state="stored",
               contents="order_id · total · ETA")
    f.end("ok", "201 — order placed", lane="web", tone="ok")
    f.end("bad", "409 out of stock", lane="web", tone="err")
    f.edge("click", "post"); f.edge("post", "stock")
    f.edge("stock", "ord", "yes"); f.edge("stock", "bad", "no", tone="err")
    f.edge("ord", "rcpt", "201 + body"); f.edge("rcpt", "ok")
    print(f.check())          # [] when the model has no holes
    doc = f.render()          # excal.Doc
    doc.save("place-order.excalidraw")

Node kinds and what they are drawn as:
  start     the initiating event                 → rounded box, muted "trigger" tag
  action    an operation or request              → rounded box (+ optional detail line)
  decision  a predicate with ≥2 labelled exits   → diamond, branch labels on the edges
  data      read/write/update/delete on a store  → record card: OP table / fields
  artifact  a cookie/token/code at one lifecycle → orange card: name · state / contents
            stage (issued, stored, carried, consumed, revoked)
  end       a terminal outcome                   → rounded box, green or red
  image     a real UI screenshot / asset         → embedded image + caption
Any node may carry note= (shown beside it) and evidence= (file:line; shown at L5,
otherwise kept in the model for review).
"""
from __future__ import annotations

import json
import re
from collections import defaultdict, deque
from pathlib import Path

from excal import (BLUE, ERR, GRAY, HAND, INK, MONO, MUTED, OK, SECTION, TONES, Box,
                   Doc, snap, text_size)

OPS = {"read", "write", "update", "delete", "query"}
STATES = {"issued", "stored", "carried", "consumed", "revoked", "exchanged"}


class Flow:
    def __init__(self, title: str, direction: str = "down", level: int = 3):
        self.title = title
        self.direction = direction  # "down" (layers are rows) — the only mode for now
        self.level = level
        self.lanes: list[dict] = []
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []

    # ------------------------------------------------------------ builders --
    def lane(self, id, label=None, tone=None, logo=None):
        self.lanes.append({"id": id, "label": label or id, "tone": tone, "logo": logo})
        return self

    def _add(self, id, kind, lane, label, **extra):
        if id in self.nodes:
            raise ValueError(f"duplicate node id {id!r}")
        if lane not in [l["id"] for l in self.lanes]:
            raise ValueError(f"node {id!r}: unknown lane {lane!r}; declare lanes first")
        self.nodes[id] = {"id": id, "kind": kind, "lane": lane, "label": label, **extra}
        return self

    def start(self, id, label, lane, note=None, evidence=None):
        return self._add(id, "start", lane, label, note=note, evidence=evidence)

    def action(self, id, label, lane, detail=None, note=None, evidence=None, tone=None):
        return self._add(id, "action", lane, label, detail=detail, note=note,
                         evidence=evidence, tone=tone)

    def decision(self, id, predicate, lane, note=None, evidence=None):
        return self._add(id, "decision", lane, predicate, note=note, evidence=evidence)

    def data(self, id, op, table, lane, fields=None, key=None, condition=None,
             note=None, evidence=None):
        op = op.lower()
        if op not in OPS:
            raise ValueError(f"data {id!r}: op must be one of {sorted(OPS)}")
        return self._add(id, "data", lane, table, op=op, fields=list(fields or []),
                         key=key, condition=condition, note=note, evidence=evidence)

    def artifact(self, id, name, lane, state, contents=None, note=None, evidence=None):
        if state not in STATES:
            raise ValueError(f"artifact {id!r}: state must be one of {sorted(STATES)}")
        return self._add(id, "artifact", lane, name, state=state, contents=contents,
                         note=note, evidence=evidence)

    def end(self, id, label, lane, tone="ok", note=None):
        return self._add(id, "end", lane, label, tone=tone, note=note)

    def image(self, id, path, lane, caption=None, width=360, note=None):
        return self._add(id, "image", lane, caption or Path(path).stem, path=str(path),
                         width=width, note=note)

    def edge(self, src, dst, label=None, tone=None, dashed=False):
        self.edges.append({"src": src, "dst": dst, "label": label, "tone": tone,
                           "dashed": dashed})
        return self

    # --------------------------------------------------------------- check --
    def check(self) -> list[str]:
        """Semantic validation. Returns problems as 'ERROR: …' / 'WARN: …' strings.
        An empty list means the model is drawable AND says something."""
        out = []
        ids = set(self.nodes)
        for e in self.edges:
            for k in ("src", "dst"):
                if e[k] not in ids:
                    out.append(f"ERROR: edge {e['src']}→{e['dst']} references unknown node {e[k]!r}")
        starts = [n for n in self.nodes.values() if n["kind"] == "start"]
        ends = [n for n in self.nodes.values() if n["kind"] == "end"]
        if not starts:
            out.append("ERROR: no start node — what initiates this flow?")
        if not ends:
            out.append("ERROR: no end node — what are the outcomes?")
        succ, pred = defaultdict(list), defaultdict(list)
        for e in self.edges:
            succ[e["src"]].append(e)
            pred[e["dst"]].append(e)
        # reachability
        seen = set()
        dq = deque(n["id"] for n in starts)
        while dq:
            n = dq.popleft()
            if n in seen:
                continue
            seen.add(n)
            for e in succ[n]:
                dq.append(e["dst"])
        for nid in self.nodes:
            if nid not in seen:
                out.append(f"ERROR: node {nid!r} is unreachable from any start")
        # per-kind rules
        bare_fn = re.compile(r"^[A-Za-z_][\w.]*(\(\))?$")
        for n in self.nodes.values():
            nid, kind = n["id"], n["kind"]
            outs = succ[nid]
            if kind == "decision":
                if len(outs) < 2:
                    out.append(f"ERROR: decision {nid!r} has {len(outs)} exit(s); a decision needs ≥2 labelled branches")
                for e in outs:
                    if not e["label"]:
                        out.append(f"ERROR: decision {nid!r} → {e['dst']} has no branch label (valid / invalid / expired …)")
                if not n["label"].rstrip().endswith("?"):
                    out.append(f"WARN: decision {nid!r} predicate should read as a question: {n['label']!r}")
            if kind == "data":
                if not n["label"]:
                    out.append(f"ERROR: data {nid!r} has no table/entity")
                if n["op"] in ("write", "update") and not n["fields"]:
                    out.append(f"WARN: {n['op']} to {n['label']!r} ({nid}) lists no fields — what is persisted?")
                if n["op"] in ("read", "query", "delete") and not (n["key"] or n["fields"]):
                    out.append(f"WARN: {n['op']} on {n['label']!r} ({nid}) names no key/criteria — selected how?")
            if kind == "action" and bare_fn.match(n["label"].strip()):
                out.append(f"WARN: action {nid!r} is a bare function name {n['label']!r} — say what it does and to what")
            if kind not in ("end",) and not outs:
                out.append(f"WARN: {kind} {nid!r} is a dead end (no outgoing edge, not an end node)")
            if kind == "end" and outs:
                out.append(f"WARN: end {nid!r} has outgoing edges")
        # artifact lifecycle: a consumed/carried artifact should have been issued/stored earlier by name
        by_name = defaultdict(list)
        for n in self.nodes.values():
            if n["kind"] == "artifact":
                by_name[n["label"]].append(n["state"])
        for name, states in by_name.items():
            if ("consumed" in states or "carried" in states) and not ({"issued", "stored"} & set(states)):
                out.append(f"WARN: artifact {name!r} is consumed/carried but never shown issued or stored")
        # behavioral emptiness: the original failure mode
        kinds = [n["kind"] for n in self.nodes.values()]
        if len(self.nodes) >= 5 and "decision" not in kinds and "data" not in kinds and "artifact" not in kinds:
            out.append("WARN: no decisions, data operations or artifacts — this is a call chain, not a flow. "
                       "Where does behavior branch? What state changes?")
        return out

    # -------------------------------------------------------------- layout --
    def _layers(self):
        """Longest-path layering over the DAG; back-edges (cycles) are detected by
        DFS and excluded from layering, then routed as return arrows."""
        succ = defaultdict(list)
        for e in self.edges:
            succ[e["src"]].append(e)
        state = {}
        back = set()

        def dfs(u):
            state[u] = 1
            for e in succ[u]:
                v = e["dst"]
                if state.get(v) == 1:
                    back.add(id(e))
                elif state.get(v) is None:
                    dfs(v)
            state[u] = 2

        for n in self.nodes:
            if state.get(n) is None:
                dfs(n)
        layer = {n: 0 for n in self.nodes}
        indeg = defaultdict(int)
        fwd = [e for e in self.edges if id(e) not in back]
        for e in fwd:
            indeg[e["dst"]] += 1
        dq = deque(n for n in self.nodes if indeg[n] == 0)
        order = []
        while dq:
            u = dq.popleft()
            order.append(u)
            for e in succ[u]:
                if id(e) in back:
                    continue
                v = e["dst"]
                layer[v] = max(layer[v], layer[u] + 1)
                indeg[v] -= 1
                if indeg[v] == 0:
                    dq.append(v)
        return layer, back

    def _size(self, n):
        k = n["kind"]
        if k in ("start", "action", "end"):
            label = n["label"] + (("\n" + n["detail"]) if n.get("detail") else "")
            tw, th = text_size(label, 18 if k != "end" else 18)
            return snap(max(200, tw + 56)), snap(max(72, th + 44))
        if k == "decision":
            tw, th = text_size(n["label"], 16)
            return snap(max(220, tw * 1.35 + 60)), snap(max(110, th * 2.2 + 40))
        if k == "data":
            body = self._data_body(n)
            tw, th = text_size(body, 13, MONO)
            hw, _ = text_size(f"{n['op'].upper()}  {n['label']}", 15, HAND)
            return snap(max(260, tw + 44, hw + 60)), snap(th + 70)
        if k == "artifact":
            body = n.get("contents") or ""
            tw, th = text_size(body, 13, MONO) if body else (0, 0)
            hw, _ = text_size(f"{n['label']}  ·  {n['state']}", 15, HAND)
            return snap(max(240, tw + 44, hw + 60)), snap((th + 70) if body else 56)
        if k == "image":
            w = n["width"]
            try:
                from PIL import Image
                with Image.open(n["path"]) as im:
                    h = w * im.height / im.width
            except Exception:
                h = w * 0.6
            return snap(w), snap(h) + 40
        return 200, 80

    def _data_body(self, n):
        lines = []
        if n.get("key"):
            lines.append(f"key  {n['key']}")
        lines += n["fields"]
        if n.get("condition"):
            lines.append(f"if   {n['condition']}")
        return "\n".join(lines)

    def layout(self, x0=0, y0=0, lane_gap=80, row_gap=110, pad=40):
        layer, back = self._layers()
        # lane columns sized by their widest node
        sizes = {nid: self._size(n) for nid, n in self.nodes.items()}
        lane_w = {l["id"]: 260 for l in self.lanes}
        per = defaultdict(lambda: defaultdict(list))   # lane -> layer -> [nid]
        for nid, n in self.nodes.items():
            per[n["lane"]][layer[nid]].append(nid)
        for lane, layers in per.items():
            for ids in layers.values():
                need = sum(sizes[i][0] for i in ids) + pad * (len(ids) + 1)
                lane_w[lane] = max(lane_w[lane], need)
        # notes widen a lane
        for nid, n in self.nodes.items():
            if n.get("note"):
                nw, _ = text_size(n["note"], 13)
                lane_w[n["lane"]] = max(lane_w[n["lane"]], sizes[nid][0] + nw + 3 * pad)
        lane_x = {}
        cx = x0 + pad
        for l in self.lanes:
            lane_x[l["id"]] = cx
            cx += lane_w[l["id"]] + lane_gap
        total_w = cx - lane_gap - x0 + pad
        # rows: nodes grouped by layer; several nodes in one lane+layer get spread
        rows = defaultdict(list)
        for nid in self.nodes:
            rows[layer[nid]].append(nid)
        row_h = {}
        for L, ids in rows.items():
            row_h[L] = max(sizes[i][1] for i in ids)
        pos = {}
        row_bounds = {}
        y = y0 + 150
        for L in sorted(rows):
            ids = rows[L]
            per_lane = defaultdict(list)
            for i in ids:
                per_lane[self.nodes[i]["lane"]].append(i)
            for lane, group in per_lane.items():
                lx = lane_x[lane]
                lw = lane_w[lane]
                k = len(group)
                total = sum(sizes[i][0] for i in group)
                gap = (lw - total) / (k + 1)
                cur = lx + gap
                for i in group:
                    w, h = sizes[i]
                    pos[i] = Box(snap(cur), snap(y + (row_h[L] - h) / 2), w, h, None)
                    cur += w + gap
            row_bounds[L] = (y, y + row_h[L])
            y += row_h[L] + row_gap
        total_h = y - row_gap - y0 + pad
        return {"pos": pos, "layer": layer, "back": back, "lane_x": lane_x, "lane_w": lane_w,
                "w": total_w, "h": total_h, "x0": x0, "y0": y0, "rows": row_bounds,
                "row_gap": row_gap}

    # -------------------------------------------------------------- render --
    def render(self, doc: Doc | None = None, x0=0, y0=0, show_evidence=None) -> Doc:
        d = doc or Doc()
        show_evidence = self.level >= 5 if show_evidence is None else show_evidence
        L = self.layout(x0, y0)
        pos, back = L["pos"], L["back"]
        frame_h = L["h"] + 60
        d.frame(x0, y0, L["w"], frame_h, self.title)
        # lanes as dashed columns
        for l in self.lanes:
            lx, lw = L["lane_x"][l["id"]], L["lane_w"][l["id"]]
            d.boundary(lx - 20, y0 + 80, lw + 40, frame_h - 110, l["label"], tone=l["tone"] or "muted")
            if l.get("logo"):
                d.logo(l["logo"], lx + lw - 50, y0 + 88, size=30)
        # nodes
        for nid, n in self.nodes.items():
            b = pos[nid]
            self._draw_node(d, n, b, show_evidence)
        # edges — count exits per (decision, side) so stacked labels don't collide
        side_idx = defaultdict(int)
        for e in self.edges:
            self._draw_edge(d, e, pos, id(e) in back, L, side_idx)
        return d

    def _blocked(self, pos, lane, x, y1, y2, skip=()):
        """Any node in `lane` whose box covers vertical segment x,[y1,y2]?"""
        lo, hi = min(y1, y2), max(y1, y2)
        for nid, b in pos.items():
            if nid in skip or self.nodes[nid]["lane"] != lane:
                continue
            if b.x - 6 <= x <= b.right + 6 and not (b.bottom <= lo or b.y >= hi):
                return True
        return False

    def _draw_node(self, d, n, b, show_evidence):
        k = n["kind"]
        if k == "start":
            d.box(b.x, b.y, n["label"], w=b.w, h=b.h, size=18)
            d.text(b.x, b.y - 22, "trigger", size=13, color=MUTED)
        elif k == "action":
            label = n["label"] + (("\n" + n["detail"]) if n.get("detail") else "")
            d.box(b.x, b.y, label, w=b.w, h=b.h, size=18, tone=n.get("tone"))
        elif k == "end":
            color = TONES[n.get("tone") or "ok"]
            d.rect(b.x, b.y, b.w, b.h, color=color)
            tw, th = text_size(n["label"], 18)
            d.text(b.x + b.w / 2, b.y + (b.h - th) / 2, n["label"], size=18, align="center", color=color)
        elif k == "decision":
            d.diamond(b.x, b.y, b.w, b.h)
            tw, th = text_size(n["label"], 16)
            d.text(b.x + b.w / 2, b.y + (b.h - th) / 2, n["label"], size=16, align="center")
        elif k == "data":
            tone = {"delete": "err", "read": "muted", "query": "muted"}.get(n["op"], "ink")
            color = TONES[tone]
            d.rect(b.x, b.y, b.w, b.h, color=color, width=1)
            d.text(b.x + 14, b.y + 12, f"{n['op'].upper()}  {n['label']}", size=15, color=color)
            d.line((b.x, b.y + 40), (b.x + b.w, b.y + 40), color=color, width=1, dashed=True)
            body = self._data_body(n)
            if body:
                d.text(b.x + 14, b.y + 52, body, size=13, font=MONO)
        elif k == "artifact":
            color = TONES["warn"]
            d.rect(b.x, b.y, b.w, b.h, color=color, width=1)
            d.text(b.x + 14, b.y + 12, f"{n['label']}  ·  {n['state']}", size=15, color=color)
            if n.get("contents"):
                d.line((b.x, b.y + 40), (b.x + b.w, b.y + 40), color=color, width=1, dashed=True)
                d.text(b.x + 14, b.y + 52, n["contents"], size=13, font=MONO)
        elif k == "image":
            d.image(n["path"], b.x, b.y, b.w, b.h - 40)
            d.text(b.x + b.w / 2, b.y + b.h - 30, n["label"], size=13, align="center", color=MUTED)
        if n.get("note"):
            d.text(b.right + 16, b.y + 4, n["note"], size=13, color=MUTED)
        if show_evidence and n.get("evidence"):
            d.text(b.x, b.bottom + 6, n["evidence"], size=11, font=MONO, color=MUTED)

    def _draw_edge(self, d, e, pos, is_back, L, side_idx):
        a, b = pos[e["src"]], pos[e["dst"]]
        tone = e.get("tone")
        src, dst = self.nodes[e["src"]], self.nodes[e["dst"]]
        src_kind = src["kind"]
        gutter = L["lane_x"][dst["lane"]] - 10          # left gutter of the destination lane
        row_after = L["rows"][L["layer"][e["src"]]][1] + L["row_gap"] / 2  # empty strip below src row
        if not is_back and b.y >= a.bottom:
            same_col = abs(a.cx - b.cx) < 40   # grid snapping can offset centers a little
            direct_ok = not self._blocked(pos, dst["lane"], b.cx, row_after, b.y, skip=(e["dst"], e["src"]))
            if src_kind == "decision" and not same_col:
                right = b.cx > a.cx
                k = side_idx[(e["src"], right)]
                side_idx[(e["src"], right)] += 1
                sx = a.right if right else a.x
                if direct_ok:
                    pts = [(sx, a.cy), (b.cx, a.cy), (b.cx, b.y)]
                else:  # descend in the destination lane's gutter, jog in just above dst
                    pts = [(sx, a.cy), (gutter, a.cy), (gutter, b.y - 24), (b.cx, b.y - 24), (b.cx, b.y)]
                # keep the branch label inside ONE lane (never on a dashed lane edge):
                # prefer the source side; if it would spill out of the source lane,
                # tuck it against the drop point inside the destination lane.
                lw_, _ = text_size(e.get("label") or "", 14)
                ly = a.cy - 26 - 22 * k
                s_lo = L["lane_x"][src["lane"]] + 8
                s_hi = L["lane_x"][src["lane"]] + L["lane_w"][src["lane"]] - 8
                d_lo = L["lane_x"][dst["lane"]] + 8
                d_hi = L["lane_x"][dst["lane"]] + L["lane_w"][dst["lane"]] - 8
                if right and sx + 12 + lw_ <= s_hi:
                    lab, align = (sx + 12, ly), "left"
                elif right and b.cx - 12 - lw_ >= d_lo:
                    lab, align = (b.cx - 12, ly), "right"
                elif not right and sx - 12 - lw_ >= s_lo:
                    lab, align = (sx - 12, ly), "right"
                elif not right and b.cx + 12 + lw_ <= d_hi:
                    lab, align = (b.cx + 12, ly), "left"
                else:
                    lab, align = (sx + 12 if right else sx - 12, ly), ("left" if right else "right")
            elif same_col and direct_ok:
                if abs(a.cx - b.cx) < 2:
                    pts = [(a.cx, a.bottom), (b.cx, b.y)]
                else:  # tiny offset: straight down, jog just above the target
                    pts = [(a.cx, a.bottom), (a.cx, b.y - 20), (b.cx, b.y - 20), (b.cx, b.y)]
                lab = (a.cx + 12, a.bottom + 8)
                align = "left"
            elif same_col:  # something sits between: go round it in the gutter
                pts = [(a.cx, a.bottom), (a.cx, row_after), (gutter, row_after),
                       (gutter, b.y - 24), (b.cx, b.y - 24), (b.cx, b.y)]
                lab = (a.cx + 12, a.bottom + 8)
                align = "left"
            else:
                if direct_ok:
                    pts = [(a.cx, a.bottom), (a.cx, row_after), (b.cx, row_after), (b.cx, b.y)]
                else:
                    pts = [(a.cx, a.bottom), (a.cx, row_after), (gutter, row_after),
                           (gutter, b.y - 24), (b.cx, b.y - 24), (b.cx, b.y)]
                lab = (a.cx + 12, a.bottom + 8)
                align = "left"
        else:
            # back edge or upward: leave from the side, travel in a channel beside the
            # lanes, enter the destination from its side
            right = b.cx >= a.cx
            ch = (max(a.right, b.right) + 60) if right else (min(a.x, b.x) - 60)
            p1 = (a.right if right else a.x, a.cy)
            p2 = (ch, a.cy)
            p3 = (ch, b.cy)
            p4 = (b.right if right else b.x, b.cy)
            pts = [p1, p2, p3, p4]
            lab = (ch + 10 if right else ch - 10, (a.cy + b.cy) / 2 - 10)
            align = "left" if right else "right"
        d.arrow(*pts, tone=tone, dashed=e.get("dashed", False))
        if e.get("label"):
            lw, lh = text_size(e["label"], 14)
            lx = lab[0] - lw if align == "right" else lab[0]
            d.rect(lx - 5, lab[1] - 3, lw + 10, lh + 6, color="transparent", fill="#ffffff",
                   width=1, rounded=False, customData={"mask": True})
            t = d.text(lx, lab[1], e["label"], size=14, tone=tone)
            t["customData"] = {"masked": True}

    # ----------------------------------------------------------------- io --
    def to_dict(self):
        return {"title": self.title, "level": self.level, "lanes": self.lanes,
                "nodes": list(self.nodes.values()), "edges": self.edges}

    def save_model(self, path):
        Path(path).write_text(json.dumps(self.to_dict(), indent=1), encoding="utf-8")
        return path
