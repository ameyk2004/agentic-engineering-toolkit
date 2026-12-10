"""One call per iteration: run a diagram build script, then lint + render every
.excalidraw it wrote (one browser for all of them) and print one compact block
per file: summary · check: lines · lint lines · png.

    python3 viz.py diagrams/.src/login.py                 # build → check/lint → PNG(s)
    python3 viz.py diagrams/.src/login.py --no-png        # build → check/lint only
    python3 viz.py diagrams/.src/login.py --crop 800,200,900,500   # zoom (no rebuild, temp-dir PNG)
    python3 viz.py diagrams/.src/login.py --embed         # PNG that re-opens as an editable scene
    python3 viz.py diagrams/login.excalidraw              # skip the build, just check a file

The build script runs with this python, in the current directory. Every line it
prints like "wrote <path>  (N elements)" (Doc.save) names an output; "check: …"
lines (System/Flow model checks) are shown in the block of the file written next.
--crop reuses what the last build of that script wrote (rebuilding only if the
script changed since) and writes the zoomed PNG to a temp dir.
Exit status: 0 clean or warnings only, 1 any ERROR (lint or check), 2 build failed
or nothing written.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

WROTE = re.compile(r"^wrote (.+?)\s+\((\d+) elements?\)\s*$")
CACHE = Path(tempfile.gettempdir()) / "visualize-viz-builds.json"


def build(script: Path, extra_echo: int = 8) -> tuple[list[Path], dict, int]:
    """Run the build script → (.excalidraw paths it wrote, {path: check lines}, returncode)."""
    p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    written, other, checks, pending = [], [], {}, []
    for line in p.stdout.splitlines():
        s = line.strip()
        m = WROTE.match(s)
        if m:
            path = Path(m.group(1))
            written.append(path)
            checks.setdefault(str(path), []).extend(pending)
            pending = []
        elif s.startswith("check:"):
            pending.append(s)
        elif s:
            other.append(line)
    if pending and written:            # printed after the save: belongs to the last file
        checks.setdefault(str(written[-1]), []).extend(pending)
    elif pending:
        other = pending + other
    if other:
        print(f"── {script.name} printed:")
        for line in other[:extra_echo]:
            print("  " + line[:200])
        if len(other) > extra_echo:
            print(f"  … +{len(other) - extra_echo} more lines")
    if p.returncode != 0:
        tail = [l for l in p.stderr.strip().splitlines() if l.strip()][-10:]
        print(f"── {script.name} FAILED (exit {p.returncode}):")
        for line in tail:
            print("  " + line[:240])
    out = [w for w in written if w.suffix == ".excalidraw"]
    if p.returncode == 0 and out:
        _remember(script, out)
    return out, checks, p.returncode


def _key(script: Path) -> str:
    return f"{Path.cwd().resolve()}::{script.resolve()}"


def _remember(script: Path, files: list[Path]) -> None:
    try:
        db = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    except (OSError, ValueError):
        db = {}
    db[_key(script)] = {"mtime": script.stat().st_mtime, "files": [str(f) for f in files]}
    try:
        CACHE.write_text(json.dumps(db))
    except OSError:
        pass


def _recall(script: Path) -> list[Path] | None:
    """Files the last build of this script wrote, if the script hasn't changed since."""
    try:
        e = json.loads(CACHE.read_text())[_key(script)]
    except (OSError, ValueError, KeyError):
        return None
    files = [Path(f) for f in e["files"]]
    if e["mtime"] != script.stat().st_mtime or not all(f.exists() for f in files):
        return None
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("target", type=Path, help="build script (.py) or .excalidraw file(s)", nargs="+")
    ap.add_argument("--no-png", action="store_true", help="check/lint only, no browser")
    ap.add_argument("--crop", type=render.parse_crop,
                    help="x,y,w,h scene region → zoomed PNG in a temp dir (reuses the last build)")
    ap.add_argument("--scale", type=float, help="px per scene unit (default: auto, long edge ~1600 px)")
    ap.add_argument("--embed", action="store_true", help="embed the scene in the PNG (re-openable in Excalidraw)")
    ap.add_argument("--all", action="store_true", help="print every issue instead of the grouped summary")
    a = ap.parse_args(argv)

    files: list[Path] = []
    checks: dict = {}
    for t in a.target:
        if t.suffix == ".py":
            reuse = _recall(t) if a.crop else None
            if reuse:
                files += reuse
                continue
            written, chk, rc = build(t)
            if rc != 0:
                return 2
            if not written:
                print(f"── {t.name}: wrote no .excalidraw (expected a 'wrote <path>  (N elements)' line — call Doc.save)")
                return 2
            files += written
            checks.update(chk)
        else:
            files.append(t)
    files = list(dict.fromkeys(files))  # a script may save the same file twice
    errors = render.process(files, no_png=a.no_png, scale=a.scale, crop=a.crop, embed=a.embed,
                            full=a.all, checks=checks)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
