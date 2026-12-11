# Reviewing a design

Use this in Step 3 (system design) and Step 4 (code design). The goal is to find what will
really hurt: security holes, missed requirements, failures nobody planned for. The goal is not
to look thorough.

## 1. Check it against the agreed problem

Go through the problem statement line by line. For each requirement, scope item and edge case,
ask: does the design handle it, and where? A requirement with no answer is a **Must fix**. If
the design reveals that the problem statement itself is missing something, for example a case
nobody mentioned, ask about only that gap first, in a reply of its own. Hold back the findings
until the developer has answered, then update Step 1 if they agree. It is fine to say that more
findings are coming.

How to tell a gap from a finding:
- A **gap** is a product decision nobody has made yet, about what *should* happen.
- A **finding** is a decided requirement the design fails, or a risk in how the design works.

If a finding depends on code you haven't read, read that code before you raise the finding.

## 2. Walk the checklists

Use only the items that apply to this design.

**Security**
- Authentication and permission checks on every new endpoint or action
- Input validation at the boundary
- Secrets: where they live and who can read them
- Injection: SQL, command, template
- CSRF and replay
- Abuse: rate limits, enumeration, brute force
- Data leaking through logs, URLs, error messages or responses
- Tenant or user isolation
- Least privilege for services and tokens

**Reliability**
- A dependency is slow or down: timeouts, retries, and whether retries are safe to repeat
- Two requests at once (race conditions)
- Partial failure: transactions, and what is left behind if something fails halfway
- Migrations and backward compatibility, including old clients and old data
- Behaviour at the stated load

**Fit**
- Matches the standards from `standards.md`
- Matches the repo's existing patterns and rules
- Breaks no existing behaviour

## 3. Sort the findings into tiers

| Tier | What qualifies |
|---|---|
| **Must fix** | Security hole, data loss or corruption, a requirement not met, existing behaviour broken |
| **Should fix** | A real risk that will likely bite: a race, an unhandled failure, a limit hit at the expected load, hard to operate |
| **Worth knowing** | At most 3, one line each |

Leave out naming, style, formatting, personal preference, and scale far beyond what was stated.

Write each finding in this shape:
- **Tier, and a title of 5 words or fewer**
- **What breaks:** a concrete scenario in 1–2 sentences ("An attacker who…", "If two requests…")
- **Fix options:** ask with a tile, for example *(a) fix A (b) fix B (c) Keep as is and accept the risk (d) Not sure yet*

If you are not sure a finding is real, say so in the finding.

**Pacing**
1. Show every finding in one short list, with Must fix first.
2. Ask the fix tiles **one call per reply**, at most 2 findings per call, Must fix first.
3. Wait for the answers before you ask the next call.
4. Put "Worth knowing" items into the artifact without asking.

## 4. When the developer's understanding is wrong

Findings about the design use the format in section 3. Use the help ladder below in two cases:
when the developer misreads the current code or a concept (the Step 2 checks, or their
explanation), and when they push back on a finding for a reason that is mistaken. Climb one rung
for each miss:

1. **Ask a question** that leads toward the gap, for example "What happens if the email isn't verified?"
2. **Give a hint:** "Look at what Google says about `email_verified`."
3. **Point to the evidence:** the file, or the standard's section.
4. **Explain it directly**, in plain words.

If the developer says "just tell me", go straight to rung 4. Once a misunderstanding is cleared
up, record it in the artifact's Design log under "Changed from". That column is their learning
record.

## 5. Tone

Be direct and specific. Don't flatter: say what is good only when it is specific and useful
("putting the state check first means a forged link never reaches Google"). Present the
improved design as their design with fixes applied, and name each fix.
