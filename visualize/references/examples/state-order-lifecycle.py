"""CONCEPTUAL state machine: an order's status.

A state machine is a System on the grid (at=(col, row)): the happy path runs
along the top and turns down the right edge, so the board stays compact; the
exits drop below it. initial() is the start dot, final(id, "NAME") a terminal
state (double outline), an edge from a state to itself a self-loop. UML
transition labels: the event as the label, `[guard] / action` as detail=.

    python3 ../../scripts/viz.py state-order-lifecycle.py   # build + lint + PNG (in cwd)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from system import System  # noqa: E402

s = System("Order status — state machine (conceptual)")
s.initial("start", at=(0, 0))
s.node("pending", "PENDING", at=(1, 0))
s.node("paid", "PAID", at=(2, 0))
s.node("packed", "PACKED", at=(3, 0))
s.node("shipped", "SHIPPED", at=(3, 1))
s.node("delivered", "DELIVERED", tone="ok", at=(3, 2))
s.final("cancelled", "CANCELLED", tone="err", at=(1, 1))
s.final("refunded", "REFUNDED", tone="err", at=(2, 2))

s.edge("start", "pending", "order.placed")
s.edge("pending", "paid", "payment.succeeded", detail="/ reserve stock")
s.edge("paid", "packed", "warehouse.packed")
s.edge("packed", "shipped", "carrier scan", detail="[label printed]")
s.edge("shipped", "delivered", "carrier.delivered", detail="/ email receipt")
s.edge("pending", "pending", "payment.failed", detail="[attempts < 3] / retry")
s.edge("pending", "cancelled", "order.cancel | timeout 30m", tone="err", detail="[no payment]")
s.edge("paid", "cancelled", "order.cancel", tone="err", detail="[not packed] / refund")
s.edge("delivered", "refunded", "return.received", tone="err", detail="[within 30 days] / refund")
s.note("refunded", "no cancel once PACKED or SHIPPED —\nthe customer refuses delivery → return.received",
       side="below")

print("\n".join(s.check()) or "check: clean")
s.render().save(sys.argv[1] if len(sys.argv) > 1 else "state-order-lifecycle.excalidraw")
