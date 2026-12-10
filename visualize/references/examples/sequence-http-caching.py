"""Sequence example: an HTTP conditional GET with an ETag.

Two participants, one question ("what does the client send the second time,
and what can come back?"), outcomes as two rows with their conditions on the
right, and a short Notes column outside the frame.

    python3 sequence-http-caching.py [out.excalidraw]   # default: diagrams/sequence-http-caching.excalidraw
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from excal import *

d = Doc()
s = Sequence(d, 0, 0, "Conditional GET (ETag)", ["Client", "API"])

s.msg("Client", "API", "GET /products/42")
s.msg("API", "Client", "200 OK + body", sub='ETag: "v7" · Cache-Control: max-age=60')
s.side("Client", "stores body + ETag", arrow_to='etag    = "v7"\nmax-age = 60 s')  # ↓ mono line
s.divider("61 s later — stale, ask again")
s.msg("Client", "API", "GET /products/42", sub='If-None-Match: "v7"')
s.msg("API", "Client", "304 Not Modified — empty body", tone="ok", note="IF unchanged")
s.msg("API", "Client", "200 OK + new body", sub='ETag: "v8"', note="IF changed")
f = s.finish()

# Notes live outside the frame, top-right, like a margin on the whiteboard
d.text(f.right + 80, f.y + 140, "Notes", size=24)
d.text(f.right + 80, f.y + 200, "304 saves bandwidth,\nnot a round trip", size=18)
d.text(f.right + 80, f.y + 280, "within max-age the client\ndoesn't ask at all", size=18)

d.save(out("sequence-http-caching"))
