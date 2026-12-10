"""CONCEPTUAL state machine: an order's status, drawn with excal primitives.

Why primitives and not System: a state machine wants a fixed reading order (the
happy path as one row, exits dropping below it) and UML-style transition labels
— `event` in mono above the arrow, `[guard] / action` muted below it. ELK lays
this out as one long strip. Terminal states get a double outline + color.

    python3 ../../scripts/viz.py state-order-lifecycle.py   # build + lint + PNG (in cwd)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from excal import MONO, Doc, TONES, bind_arrow  # noqa: E402

d = Doc()
W, H = 1900, 660
d.frame(0, 0, W, H, "Order status — state machine (conceptual)")

ROW, BW, BH, STEP = 260, 180, 80, 360          # happy-path row y, box size, column pitch


def state(x, y, name, tone=None, terminal=False):
    b = d.box(x, y, name, w=BW, h=BH, tone=tone, label_color=TONES[tone])
    if terminal:                                # UML final-state hint: inner outline
        d.rect(x + 6, y + 6, BW - 12, BH - 12, color=TONES[tone], width=1)
    return b


def across(a, b, event, rest=None):
    """Horizontal transition a → b: event (mono) above the arrow, rest (muted) below."""
    d.connect(a, b)
    d.text((a.right + b.x) / 2, a.cy - 34, event, size=15, font=MONO, align="center")
    if rest:
        d.text((a.right + b.x) / 2, a.cy + 10, rest, size=15, tone="muted", align="center")


def beside(x, y, event, rest=None, align="left"):
    """Label for a vertical leg: event (mono) with `[guard] / action` under it."""
    d.text(x, y, event, size=15, font=MONO, align=align)
    if rest:
        d.text(x, y + 24, rest, size=15, tone="muted", align=align)


xs = [220 + i * STEP for i in range(5)]
pending, paid, packed, shipped, delivered = (
    state(x, ROW, n, tone="ok" if n == "DELIVERED" else None)
    for x, n in zip(xs, ["PENDING", "PAID", "PACKED", "SHIPPED", "DELIVERED"]))
cancelled = state((pending.cx + paid.cx) / 2 - BW / 2, 500, "CANCELLED", tone="err", terminal=True)
refunded = state(delivered.x, 500, "REFUNDED", tone="err", terminal=True)

# initial pseudo-state
dot = d.ellipse(50, pending.cy - 12, 24, 24, backgroundColor="#1e1e1e")
bind_arrow(d.arrow((80, pending.cy), (pending.x - 6, pending.cy)), dot, pending.el)
d.text((80 + pending.x) / 2, pending.cy - 34, "order.placed", size=15, font=MONO, align="center")

# happy path
across(pending, paid, "payment.succeeded", "/ reserve stock")
across(paid, packed, "warehouse.packed")
across(packed, shipped, "carrier scan", "[label printed]")
across(shipped, delivered, "carrier.delivered", "/ email receipt")

# self-loop: a failed payment keeps the order PENDING
lx0, lx1, ly = pending.x + 40, pending.right - 40, ROW - 50
bind_arrow(d.arrow((lx0, ROW - 6), (lx0, ly), (lx1, ly), (lx1, ROW - 6)), pending.el, pending.el)
beside(pending.cx, ly - 52, "payment.failed", "[attempts < 3] / retry", align="center")

# exits to terminal states
d.connect(pending, cancelled, via="v", tone="err")
beside(pending.cx - 14, 400, "order.cancel | timeout 30m", "[no payment]", align="right")
d.connect(paid, cancelled, via="v", tone="err")
beside(paid.cx + 14, 400, "order.cancel", "[not packed] / refund")
d.connect(delivered, refunded, tone="err")
beside(delivered.cx - 14, 386, "return.received", "[within 30 days]\n/ refund", align="right")

# the rule a newcomer asks about
d.text(packed.x, 516, "no cancel once PACKED or SHIPPED —\n"
       "the customer refuses delivery → return.received", size=16, tone="muted")

d.save(sys.argv[1] if len(sys.argv) > 1 else "state-order-lifecycle.excalidraw")
