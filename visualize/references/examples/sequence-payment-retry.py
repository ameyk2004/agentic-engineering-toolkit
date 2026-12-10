"""Sequence example: an idempotent payment that times out and is retried.

The question: "the provider timed out and the client retried; was the card
charged twice?" One key travels on every hop; the UNIQUE row and the
provider's replay of the stored result are where the answer lives. Calls are
solid, replies dashed (ret), failure red, the safe outcome green.

    python3 sequence-payment-retry.py [out.excalidraw]   # default: diagrams/sequence-payment-retry.excalidraw
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from excal import *

d = Doc()
s = Sequence(d, 0, 0, "Idempotent payment — timeout, then retry",
             ["Client", "Orders API", ("Postgres", None, "postgresql"), ("Payments provider", "blue")])

s.msg("Client", "Orders API", "POST /orders/981/pay", sub="Idempotency-Key: k_7f3a")
s.msg("Orders API", "Postgres", "INSERT payments", sub="key k_7f3a · status pending",
      note="UNIQUE (key)")
s.msg("Orders API", "Payments provider", "POST /charges", sub="Idempotency-Key: k_7f3a · 42.00",
      note="card charged —\nch_55 created")
s.ret("Payments provider", "Orders API", "no reply in 10 s — timeout", tone="err")
s.ret("Orders API", "Client", "504 — try again", tone="err")

s.divider("RETRY (same key)")
s.msg("Client", "Orders API", "POST /orders/981/pay", sub="Idempotency-Key: k_7f3a")
s.begin_block("same key → nothing new is created", tone="ok")
s.msg("Orders API", "Postgres", "INSERT payments", sub="key k_7f3a → unique violation, reuse the row")
s.msg("Orders API", "Payments provider", "POST /charges", sub="Idempotency-Key: k_7f3a")
s.ret("Payments provider", "Orders API", "200 · same charge ch_55", tone="ok",
      note="key seen → replays\nthe stored result")
s.end_block()
s.msg("Orders API", "Postgres", "UPDATE status paid · charge ch_55")
s.ret("Orders API", "Client", "200 OK — charged once", tone="ok")
s.finish()

d.save(out("sequence-payment-retry"))
