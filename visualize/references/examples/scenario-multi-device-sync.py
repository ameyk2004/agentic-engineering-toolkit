"""Scenario example: one person, two devices, one sync service.

Told from the user's side: the person is the subject on the left, the
numbered arrows are things *she* does or sees, each environment card lists
where state lives on that device (monospace, exact), and server internals
sit in their own boundary on the right ("what the server keeps").

    python3 scenario-multi-device-sync.py [out.excalidraw]   # default: diagrams/scenario-multi-device-sync.excalidraw
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from excal import *
import icons

d = Doc()
d.frame(0, 0, 2240, 960, "Scenario — one file, two devices")

# the person: a library figure, name + id underneath
alex = icons.draw(d, "pose:Standing Right", 60, 400, size=170)
d.text(alex.cx, alex.bottom + 20, "Alex", size=24, align="center")
d.text(alex.cx, alex.bottom + 60, "user id · u_8812", size=18, align="center")

# one card per device: what that device holds right now (after step 2)
phone = d.card(780, 160, 400, "iPhone · Files app", tone="warn", body_size=14, body=(
    "local cache  (app container)\n"
    "  report.md   v3   my edit\n\n"
    "sync cursor\n"
    "  cursor = c_91\n\n"
    "pending uploads\n"
    "  (empty, v3 was sent)\n\n"
    "Keychain\n"
    "  auth token  device = iphone"))
mac = d.card(780, 560, 400, "MacBook · Desktop client", tone="blue", body_size=14, body=(
    "local cache  ~/Sync\n"
    "  report.md   v2   until it syncs\n\n"
    "sync cursor\n"
    "  cursor = c_88\n\n"
    "pending uploads\n"
    "  notes.txt   edited offline\n\n"
    "Keychain\n"
    "  auth token  device = macbook"))
d.note(phone.right + 20, phone.y - 60, "separate cursor\nseparate cache")
d.note(mac.right + 20, mac.bottom + 10, "separate cursor\nseparate cache")

# the service: name on top, what it does in mono
svc = d.panel(1380, 440, "Sync service", "stores blocks by sha256\nkeeps one cursor per device")

d.connect(alex, phone, "1  I edit report.md on my phone", via="diag")
d.connect(phone, svc, "2  my phone uploads v3", via="diag")
d.connect(svc, mac, "3  my Mac asks: what changed\n    since c_88?", via="diag")
d.connect(alex, mac, "4  later, my Mac has v3", via="diag")

# server internals stay out of the user's half
d.boundary(1880, 220, 320, 440, "what the server keeps")
blocks = d.store(1920, 280, "blocks", schema="PK sha256", w=240)
devices = d.store(1920, 460, "devices", schema="PK device_id · cursor", w=240)
d.connect(svc, blocks, "PUT block")
d.connect(svc, devices, "SET cursor")

d.save(out("scenario-multi-device-sync"))
