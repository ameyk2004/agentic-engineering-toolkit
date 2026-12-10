"""C4 LEVEL 1 — system context (conceptual): a ride-hailing platform.

The system is ONE box; around it only people and external systems. Every edge
says intent + protocol ("streams GPS [WebSocket]"), nothing about internals.
Context views have no order, so numbered=False. External systems are blue;
only the people get a figure (icon=None elsewhere keeps C4 text-first).

    python3 ../../scripts/viz.py c4-context-ride-hailing.py   # build + lint + PNG (in cwd)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from system import System  # noqa: E402

s = System("Ride-hailing — system context (C4 L1, conceptual)", direction="right", level=2,
           numbered=False)

s.node("rider", "Rider", kind="person", icon="pose:Wave", tech="[Person] rider app")
s.node("driver", "Driver", kind="person", icon="pose:Standing Right", tech="[Person] driver app")
s.node("platform", "Ride-hailing platform", kind="system", icon=None,
       tech="[Software system] match · price · trips")
s.node("maps", "Maps API", kind="external", icon=None, tech="[External system]", tone="blue")
s.node("pay", "Payment provider", kind="external", icon=None, tech="[External system]", tone="blue")
s.node("notify", "SMS / Push", kind="push", icon=None, tech="[External system] APNs · FCM",
       tone="blue")   # icon=None: "FCM" in tech would pull in a brand logo

s.edge("rider", "platform", "books rides, pays, rates\n[HTTPS · JSON]")
s.edge("driver", "platform", "goes online, streams GPS\n[WebSocket]")
s.edge("platform", "maps", "routes, ETAs, geocoding\n[HTTPS]")
s.edge("platform", "pay", "charge rider, pay driver\n[HTTPS]")
s.edge("pay", "platform", "payment result\n[webhook]", async_=True)
s.edge("platform", "notify", "driver arriving, receipts\n[HTTPS]")

print("\n".join(s.check()) or "check: clean")
s.render().save(sys.argv[1] if len(sys.argv) > 1 else "c4-context-ride-hailing.excalidraw")
