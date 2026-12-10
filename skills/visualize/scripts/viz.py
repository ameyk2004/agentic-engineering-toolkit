"""One call per iteration: run a diagram build script, then lint + render every
.excalidraw it wrote (one browser for all of them) and print a compact report.

    python3 viz.py diagrams/.src/login.py                 # build → lint → PNG(s)
    python3 viz.py diagrams/.src/login.py --no-png        # build → lint only
    python3 viz.py diagrams/.src/login.py --crop 800,200,900,500   # zoomed PNG of a scene region
    python3 viz.py diagrams/.src/login.py --embed         # PNG that re-opens as an editable scene
    python3 viz.py diagrams/login.excalidraw              # skip the build, just check a file

The build script runs with this python, in the current directory; every line it
prints like "wrote <path>  (N elements)" (what Doc.save prints) is picked up.
Exit status: 0 clean or warnings only, 1 any ERROR, 2 build failed / nothing written.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

WROTE = re.compile(r"^wrote (.+?)\s+\((\d+) elements?\)\s*$")


def build(script: Path, extra_echo: int = 12) -> tuple[list[Path], int]:
    """Run the build script; return (.excalidraw paths it wrote, returncode)."""
    p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    written, other = [], []
    for line in p.stdout.splitlines():
        m = WROTE.match(line.strip())
        if m:
            written.append(Path(m.group(1)))
        elif line.strip():
            other.append(line)
    if other:  # e.g. Flow.check() problems — worth seeing, but keep it short
        print(f"── {script.name} printed:")
        for line in other[:extra_echo]:
            print("  " + line[:200])
        if len(other) > extra_echo:
            print(f"  … +{len(other) - extra_echo} more lines")
    if p.returncode != 0:
        tail = [l for l in p.stderr.strip().splitlines() if l.strip()][-12:]
        print(f"── {script.name} FAILED (exit {p.returncode}):")
        for line in tail:
            print("  " + line[:240])
    return [w for w in written if w.suffix == ".excalidraw"], p.returncode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("target", type=Path, help="build script (.py) or .excalidraw file(s)", nargs="+")
    ap.add_argument("--no-png", action="store_true", help="lint only, no browser")
    ap.add_argument("--crop", type=render.parse_crop, help="x,y,w,h scene region → <name>.crop.png")
    ap.add_argument("--scale", type=float, help="px per scene unit (default: auto, long edge ~1600 px)")
    ap.add_argument("--embed", action="store_true", help="embed the scene in the PNG (re-openable in Excalidraw)")
    ap.add_argument("--all", action="store_true", help="print every issue instead of the grouped summary")
    a = ap.parse_args(argv)

    files: list[Path] = []
    for t in a.target:
        if t.suffix == ".py":
            written, rc = build(t)
            if rc != 0:
                return 2
            if not written:
                print(f"── {t.name}: wrote no .excalidraw (expected a 'wrote <path>  (N elements)' line — call Doc.save)")
                return 2
            files += written
        else:
            files.append(t)
    files = list(dict.fromkeys(files))  # a script may save the same file twice
    errors = render.process(files, no_png=a.no_png, scale=a.scale, crop=a.crop, embed=a.embed, full=a.all)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
