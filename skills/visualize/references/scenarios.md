# Scenario boards and attack scenes

## Scenario = the user's perspective

Use when the question is "where does my data / state live" or "what does this
mean for the person using it". Example: `examples/scenario-multi-device-sync.py`.

- The person is the protagonist, leftmost (`icons.draw(d, "person", …)` or a
  `people:`/`pose:` library figure), name + one id line under it; arrows fan
  out to their environments.
- Each environment is a `card` (device · app) whose monospace body lists what
  it holds: local files, cursors, tokens, caches — with TTLs.
- Number the person's own actions in first/second person ("1  I edit
  report.md on my phone"). Caption state by what it MEANS for them ("this
  laptop keeps working offline"), not by internal verbs.
- Server internals go in a separate dashed boundary on the right, "what the
  server keeps", so the user's half stays human.
- Note the consequences they care about: what survives, what is lost, what
  they must redo.

## Attack scenes

When the user says "attack", "what if someone steals / replays / forges X":
draw the ATTACK, not only the defense. Example:
`examples/sequence-webhook-replay-attack.py`.

- The attacker is a visible actor: a red sequence participant
  `("Attacker", "err")` or the `attacker` icon in red. The victim appears too.
- Fence the attack with `begin_block("ATTACK — …", tone="err")`; setup above.
- Number the attacker's moves in red, saying what they hold at each step.
- Show the exact check that STOPS it, in green, with the real behaviour
  ("timestamp older than 5 min → 400"), and what the attacker walks away
  with — usually "nothing"; say so.
- If it partially works, show the blast radius honestly in red and what
  limits it.
- End with the victim's experience — an attack scene is also a recovery story.
