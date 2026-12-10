"""Sequence example, attack scene: replaying a captured webhook.

The attacker is a red participant; their numbered moves are red, the exact
check that stops each one is green, and the block ends with what they walk
away with. The legitimate flow runs before and after, unaffected.

    python3 sequence-webhook-replay-attack.py [out.excalidraw]   # default: diagrams/sequence-webhook-replay-attack.excalidraw
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from excal import *

d = Doc()
s = Sequence(d, 0, 0, "Webhook replay attack",
             [("Payment provider", "blue"), ("Attacker", "err"), "Webhook endpoint",
              ("Postgres", None, "postgresql")])

s.msg("Payment provider", "Webhook endpoint", "POST /webhooks/payments",
      sub="Signature: t=1733…,v1=hmac…\nbody { id: evt_42, … }")
s.msg("Webhook endpoint", "Webhook endpoint", "HMAC valid · t within 5 min")
s.msg("Webhook endpoint", "Postgres", "INSERT processed_events", sub="evt_42 · PK event_id")
s.ret("Webhook endpoint", "Payment provider", "200 OK — order fulfilled", tone="ok")

s.begin_block("ATTACK — replay a captured webhook", tone="err")
s.side("Attacker", "1  captures a valid request\n    from a leaked log", tone="err")
s.msg("Attacker", "Webhook endpoint", "2  replays it 10 min later", tone="err",
      sub="same body · same Signature")
s.ret("Webhook endpoint", "Attacker", "400 rejected", tone="ok",
      note="IF t older than 5 min")
s.ret("Webhook endpoint", "Attacker", "200 no-op", tone="ok",
      note="IF sooner, but evt_42\nis already processed")
s.side("Attacker", "walks away with nothing —\nno double fulfilment", tone="err")
s.end_block()

s.msg("Payment provider", "Webhook endpoint", "next real webhook evt_43",
      sub="fresh t · new id → processed as usual")
s.finish()

d.save(out("sequence-webhook-replay-attack"))
