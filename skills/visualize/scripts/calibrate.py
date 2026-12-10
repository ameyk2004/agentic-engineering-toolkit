"""Measure the real glyph advances of the fonts Excalidraw exports with and
write scripts/metrics.json (consumed by excal.text_size and render.lint).

    python3 calibrate.py            # measure, write metrics.json, validate
    python3 calibrate.py --check    # only validate the existing metrics.json

How: the same offline page render.py uses exports a scene containing every
character in every font, so exportToSvg inlines exactly the font files it
renders with; canvas measureText (100px) then gives per-character advances in
em. Family 2 (Helvetica) is a *local* font in Excalidraw 0.18.1 — the render
page maps it to the system Helvetica, else the bundled Liberation Sans
(metric-compatible); both are measured and compared.

Validation renders ~20 sample strings as real text elements, reads each SVG
<text> width, and reports the error of metrics.json vs the old heuristic.

metrics.json: {"version":1,"fonts":{"5":{"default":em,"adv":{"a":em,...},"lineHeight":1.25},...}}
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render as R  # noqa: E402

FONTS = {5: "Excalifont", 3: "Cascadia", 2: "Helvetica", 6: "Nunito", 1: "Virgil"}
CHARS = "".join(chr(c) for c in range(32, 127)) + "→←↑↓↔·—–…✓✗×≤≥•★λ" + "≈≠≫≪√±°’‘“”€£"
# Excalidraw 0.18.1 FONT_METADATA line heights (re-read from bundle.js when possible)
LINE_HEIGHT = {1: 1.25, 2: 1.15, 3: 1.2, 5: 1.25, 6: 1.35}

SAMPLES = [  # (text, size, font)
    ("POST /api/v1/urls", 16, 5), ("Load balancer (L7)", 20, 5), ("url-write svc", 20, 5),
    ("R5  miss → SELECT long_url WHERE code=$1", 16, 5), ("Cookie does not EXIST", 18, 5),
    ("302 Location: long_url", 13, 5), ("HIT → 302 from edge", 13, 5), ("WWW mmm iii lll", 20, 5),
    ("UPDATE_ROLLBACK_COMPLETE — old stack restored,", 16, 5), ("signed out in this browser — every app", 20, 5),
    ("code PK · long_url", 14, 3), ("HttpOnly · Secure · Lax · 10 min", 12, 3),
    ("Set-Cookie  __Host-esp_session = ;  Max-Age 0", 13, 3),
    ("Mac · Chrome   Product SPA", 16, 2), ("Environment card header", 16, 2),
    ("ApiUrl · TableName", 14, 6), ("Nunito sample ✓ done", 18, 6),
    ("Virgil legacy label", 20, 1), ("A quick brown fox jumps", 24, 1), ("tiny 12px note: ttl ≤ 60s", 12, 5),
]


def old_text_size(text: str, size: float, font: int = 5) -> float:
    """excal.text_size as it was before metrics.json (frozen for the before/after report)."""
    lines = text.split("\n")
    if font == 3:
        return max(len(l) for l in lines) * size * 0.6
    def lw(l):
        t = 0.0
        for ch in l:
            t += 0.66 if (ch.isupper() or ch.isdigit()) else 0.32 if ch in "il.,:;'|!" else 0.35 if ch == " " else 0.56
        return t * size
    return max(lw(l) for l in lines)


def _text_el(i, s, size, font, y):
    return {"id": f"t{i}", "type": "text", "x": 0, "y": y, "width": 10, "height": size * 1.25,
            "text": s, "originalText": s, "fontSize": size, "fontFamily": font, "textAlign": "left",
            "verticalAlign": "top", "lineHeight": 1.25, "strokeColor": "#1e1e1e", "angle": 0,
            "seed": 1, "version": 1, "versionNonce": 1, "isDeleted": False, "groupIds": [],
            "frameId": None, "boundElements": None, "containerId": None, "autoResize": True,
            "roughness": 0, "opacity": 100, "strokeWidth": 1, "strokeStyle": "solid",
            "fillStyle": "solid", "backgroundColor": "transparent", "roundness": None,
            "updated": 1, "link": None, "locked": False}


MEASURE_JS = """async ({els, chars, ids}) => {
  const root = document.getElementById('root'); root.innerHTML = '';
  const svg = await window.exportToSvg({elements: els, appState: {exportBackground: true}, files: {}});
  root.appendChild(svg);
  const lib = new FontFace('Liberation Sans', 'url(fonts/Liberation/LiberationSans-Regular.woff2)');
  document.fonts.add(await lib.load());
  await document.fonts.ready;
  const texts = [...svg.querySelectorAll('text')];
  const famOf = {};
  els.forEach((e, i) => { famOf[e.fontFamily] = texts[i].getAttribute('font-family'); });
  for (const f of Object.values(famOf)) await document.fonts.load('100px ' + f, chars);
  const ctx = document.createElement('canvas').getContext('2d');
  const out = {};
  for (const id of ids) {
    const fam = id === 'liberation' ? '"Liberation Sans"' : famOf[id];
    ctx.font = '100px ' + fam;
    const adv = {};
    for (const ch of chars) adv[ch] = ctx.measureText(ch).width / 100;
    out[id] = {family: fam, adv};
  }
  return out;
}"""

VALIDATE_JS = """async ({els}) => {
  const root = document.getElementById('root'); root.innerHTML = '';
  const svg = await window.exportToSvg({elements: els, appState: {exportBackground: true}, files: {}});
  root.appendChild(svg);
  await document.fonts.ready;
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  return [...svg.querySelectorAll('text')].map(t => [t.textContent, t.getBBox().width, t.getComputedTextLength()]);
}"""


def bundle_line_heights() -> dict:
    try:
        src = (R.RENDERER / "bundle.js").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {}
    names = {v: k for k, v in FONTS.items()}
    lh = {}
    for name, val in re.findall(r"\[\w+\.(\w+)\]:\{metrics:\{unitsPerEm:[\de.]+,ascender:-?\d+,descender:-?\d+,lineHeight:([\d.]+)\}", src):
        if name in names:
            lh[names[name]] = float(val)
    return lh


def measure(r: R.Renderer) -> dict:
    els = [_text_el(f, CHARS, 20, f, i * 40) for i, f in enumerate(FONTS)]
    raw = r.page.evaluate(MEASURE_JS, {"els": els, "chars": CHARS, "ids": [*FONTS, "liberation"]})
    lh = {**LINE_HEIGHT, **bundle_line_heights()}
    fonts = {}
    for f in FONTS:
        adv = {ch: round(w, 4) for ch, w in raw[str(f)]["adv"].items()}
        lower = [adv[c] for c in "abcdefghijklmnopqrstuvwxyz"]
        fonts[str(f)] = {"default": round(sum(lower) / len(lower), 4), "adv": adv, "lineHeight": lh[f]}
        print(f"  font {f} {FONTS[f]:<10} family={raw[str(f)]['family']!r:<40} default={fonts[str(f)]['default']:.3f}em")
    hv, lb = raw["2"]["adv"], raw["liberation"]["adv"]
    ascii_ = [chr(c) for c in range(32, 127)]
    diff = max(abs(hv[c] - lb[c]) for c in ascii_)
    tot = sum(hv[c] for c in ascii_) / sum(lb[c] for c in ascii_) - 1
    print(f"  Helvetica (as rendered here) vs Liberation Sans: max |Δadv| {diff:.3f}em, total width {tot:+.1%}")
    return {"version": 1, "fonts": fonts}


def validate(r: R.Renderer) -> tuple[float, float]:
    els = [_text_el(i, s, size, font, i * 40) for i, (s, size, font) in enumerate(SAMPLES)]
    got = r.page.evaluate(VALIDATE_JS, {"els": els})
    R._M = None  # reload metrics.json
    eo, en = [], []
    print(f"  {'sample':<43}{'font':>4}{'size':>5}{'actual':>8}{'old':>7}{'err':>6}{'new':>8}{'err':>7}")
    for (s, size, font), (_, bw, _len) in zip(SAMPLES, got):
        old = old_text_size(s, size, font)
        new = R.text_width(s, size, font)
        eo.append(abs(old - bw) / bw)
        en.append(abs(new - bw) / bw)
        print(f"  {s[:42]:<43}{font:>4}{size:>5}{bw:>8.1f}{old:>7.0f}{(old - bw) / bw:>+6.0%}"
              f"{new:>8.1f}{(new - bw) / bw:>+7.1%}")
    mo, mn = sum(eo) / len(eo), sum(en) / len(en)
    print(f"  width error vs rendered SVG — old heuristic: mean {mo:.1%}, max {max(eo):.1%} · "
          f"metrics.json: mean {mn:.2%}, max {max(en):.2%}  ({len(SAMPLES)} samples)")
    return mo, mn


def main():
    ap = argparse.ArgumentParser(description="calibrate font metrics for excal.py / render.py")
    ap.add_argument("--check", action="store_true", help="validate the existing metrics.json only")
    a = ap.parse_args()
    with R.Renderer() as r:
        if not a.check:
            m = measure(r)
            R.METRICS.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
            print(f"wrote {R.METRICS}  ({len(m['fonts'])} fonts × {len(CHARS)} chars)")
        validate(r)


if __name__ == "__main__":
    main()
