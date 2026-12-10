"""Composed architectural flow: refunding a paid order — the short, ordered kind.

The numbered steps beside the Refunds box are the order that matters (validate,
mark pending, call the provider); the edges carry on the count (4, 5, 6) so the
whole story reads 1 → 6, ending back on the admin page.

    python3 flow-refund.py [out.excalidraw]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts"))
from system import System  # noqa: E402

s = System("REFUND", style="section")

s.card("admin", "Mac · Chrome   Shop admin", at=(0, 0), logo="googlechrome", button="Refund $42",
       caption="lands back here")
s.node("refunds", "Refunds", at=(1, 0), tech="orders-api · refund.go")
s.node("psp", "Payment provider", at=(2, 0), badge=("Refunded", "ok"))
s.node("hook", "Payments webhook", at=(2, 1))
s.state("reversed", "payment REVERSED", tone="err", at=(1, 1))

s.steps("refunds", [
    ("validate", "amount ≤ captured − already refunded — else 422, never twice"),
    ("UPDATE  payments", "status = REFUND_PENDING · refund_id = uuid()"),
    ("call the provider", "Idempotency-Key = refund_id — a retry can't refund twice"),
])
s.note("psp", "provider moves the money back to the card;\nwe only ever hold its refund id", side="right")
s.record("hook", "UPDATE  payments", "status = REFUNDED · refunded_at = now()")
s.record("hook", "UPDATE  orders", "status = REFUNDED")

s.edge("admin", "refunds", "POST /orders/{id}/refund", step=False, detail="{ amount, reason } · Cookie: session")
s.edge("refunds", "psp", "POST /v1/refunds", step=4, detail="{ payment_id, amount }")
s.edge("psp", "hook", "POST /webhooks/payments", step=5, detail="refund.succeeded · signature verified")
s.edge("hook", "reversed", "both rows updated", step=False)
s.edge("reversed", "admin", "SSE  order.refunded", step=6, via="bottom")

s.outcome("order REFUNDED — the admin page shows it", near="admin",
          detail="the card is credited in 5–10 days; the order keeps its payment history")

print("\n".join(s.check()) or "check: clean")
s.render().save(sys.argv[1] if len(sys.argv) > 1 else "flow-refund.excalidraw")
