"""Screenshot a web page or a local HTML file for embedding in a diagram.

    python3 snap.py https://example.com/checkout out.png --width 900 --height 600
    python3 snap.py ./checkout.html out.png --selector .card   # crop to an element

Uses Playwright Chromium (installed by setup.sh). Local files may reference a
CSS file next to them. A real screenshot of the real UI beats a mockup every
time — use this when the flow has a screen the user actually sees.
"""
import argparse, os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("target"); ap.add_argument("out")
ap.add_argument("--width", type=int, default=1000); ap.add_argument("--height", type=int, default=700)
ap.add_argument("--selector"); ap.add_argument("--dark", action="store_true")
ap.add_argument("--scale", type=int, default=2)
a = ap.parse_args()
url = a.target if a.target.startswith("http") else Path(a.target).resolve().as_uri()
with sync_playwright() as p:
    kw = {}
    if os.environ.get("VISUALIZE_CHROME"):
        kw["executable_path"] = os.environ["VISUALIZE_CHROME"]
    b = p.chromium.launch(**kw)
    pg = b.new_page(viewport={"width": a.width, "height": a.height}, device_scale_factor=a.scale,
                    color_scheme="dark" if a.dark else "light")
    pg.goto(url); pg.wait_for_timeout(900)
    (pg.query_selector(a.selector) if a.selector else pg).screenshot(path=a.out)
    b.close()
print("wrote", a.out)
