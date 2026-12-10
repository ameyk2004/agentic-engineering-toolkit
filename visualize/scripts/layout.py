"""ELK.js auto-layout bridge. Pass an ELK JSON graph, get it back with x/y on
every node and bend points on every edge (https://eclipse.dev/elk/reference.html).

    from layout import elk, have_elk
    g = {"id": "root", "layoutOptions": {"elk.algorithm": "layered"},
         "children": [{"id": "a", "width": 160, "height": 60}, ...],
         "edges": [{"id": "e1", "sources": ["a"], "targets": ["b"]}]}
    out = elk(g)   # same structure, positions filled in (children relative to parent)

Needs node + .renderer/elk.bundled.js (setup.sh). have_elk() says whether it can run.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_RUNNER = _HERE / "elk_run.cjs"
_BUNDLE = _HERE.parent / ".renderer" / "elk.bundled.js"


def have_elk() -> bool:
    return bool(shutil.which("node")) and _BUNDLE.exists()


def elk(graph: dict, timeout: float = 60) -> dict:
    if not have_elk():
        raise RuntimeError("ELK unavailable: needs node and .renderer/elk.bundled.js (run scripts/setup.sh)")
    p = subprocess.run(["node", str(_RUNNER)], input=json.dumps(graph), capture_output=True,
                       text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or "elk layout failed")
    return json.loads(p.stdout)
