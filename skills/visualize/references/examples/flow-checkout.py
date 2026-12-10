"""Composed architectural flow: a hosted-payment checkout, as one loop on one screen.

Grid mode: every piece gets at=(col, row); column widths, row heights, routes and
label room are computed. The story runs clockwise — the shop card on the left, the
hosted page and the provider across the top, the webhook back in the middle, the
redirect home along the bottom.

    python3 flow-checkout.py [out.excalidraw]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts"))
from system import System  # noqa: E402

s = System("CHECKOUT", style="section")

s.card("shop", "Mac · Chrome   Shop SPA", at=(0, 1), logo="googlechrome", button="Pay $42",
       caption="lands back here")
s.node("cart", "Cart check", at=(1, 1))
s.state("valid", "Cart VALID", tone="ok", at=(1, 0))
s.state("empty", "Cart EMPTY", tone="err", at=(1, 2))
s.image("page", os.path.join(HERE, "assets", "checkout-page.png"), at=(2, 0), w=440,
        caption="pay.example.com  /c/cs_123")
s.node("psp", "Payment provider", at=(3, 0), badge=("Paid", "ok"))
s.node("hook", "Payments webhook", at=(3, 1))

s.record("cart", "WRITE  orders", "order_id · cart_id · amount\nstatus = PENDING · idem_key UNIQUE")
s.record("hook", "UPDATE  orders", "status = PAID · paid_at = now()")
s.record("hook", "WRITE  payments", "event_id UNIQUE · order_id · amount")
s.note("psp", "card data never touches our servers —\nPCI scope stays with the provider", side="right")

s.edge("shop", "cart", "POST /checkout", detail="{ cart_id, Idempotency-Key }")
s.edge("cart", "valid", "items in stock · total > 0")
s.edge("valid", "page", "302 hosted checkout URL", detail="session = cs_123 · expires 30 min")
s.edge("page", "psp", "PAYS")
s.edge("psp", "hook", "POST /webhooks/payments", detail="signature verified · idempotent by event id")
s.edge("cart", "empty", "no items")
s.edge("empty", "shop", "409 cart_empty", tone="err")
s.edge("psp", "shop", "302 success_url  /orders/{id}", via="bottom", detail="order page polls GET /orders/{id}")

s.outcome("order PAID — receipt emailed", near="shop",
          detail="a retried webhook hits event_id UNIQUE and changes nothing")

print("\n".join(s.check()) or "check: clean")
s.render().save(sys.argv[1] if len(sys.argv) > 1 else "flow-checkout.excalidraw")
