---
name: design-discussion
description: >-
  Use when a developer wants to plan, think through or design a new feature, change or system
  before building it, and wants to stay the author of the design instead of accepting an
  AI-proposed one. Examples: "let's design X", "help me plan this feature", "discuss the design
  for…", "review my design", "I want to understand this before we build it", "/engineering:design-discussion".
  Ends at an approved design spec. Not for writing the code, and not for testing or reviewing
  code that is already written.
---

# Design Discussion

The developer designs the feature, and you help them do it well. You explain the current code,
ask sharp questions, check the design against the problem and the standards, and point out real
risks. **The developer thinks first and decides; you sharpen.** The output is one Claude artifact,
"&lt;Feature&gt; — Design", which is the spec that any model or parallel agents can build from. (With
no artifact tool, it is a local HTML file instead: see references/artifact.md.) You write no code
in this skill.

## Ground rules

1. **Questions are tiles.** Ask every question with `AskUserQuestion`: a short question, 2–4
   concrete options, and at most 2 related questions per call. Make **one call per reply**, wait
   for the answers, then go on. Ask first the questions whose answers change the design the
   most. The developer types only when they explain their own problem, understanding or
   design.
2. **Plain words.** Use short sentences. Explain a technical term in a few words the first time
   it appears. Refer to files by name, and give a line number only when the line is the point.
3. **The developer goes first.** Propose a design only after they choose "Recommend options".
   Never put the answer inside a clarifying question. Fix options for a finding in *their*
   design are fine (see review.md).
   - If they say "just give me your design" at the start, treat it as choosing "Recommend
     options". Say so, still do Steps 1–2 briefly, then give 2 options in Step 3.
4. **Claims rest on evidence.** Describe code only after reading it in this session. Mark a
   standard "Checked" only after opening its text; otherwise mark it "To verify".
5. **The developer decides.** When they ask for your opinion, give it plainly, then follow their
   call. State the caveats that remain without inflating them.
6. **One artifact per discussion.** Edit it in place as decisions are made. It holds the current
   design, not the chat.

## The five steps

| Step | You | Developer | Artifact |
|---|---|---|---|
| 1 Problem | Ask clarifying tiles | Describes the feature | Create it as a Draft: header + Problem |
| 2 Current picture | Read the code, explain it, ask 1–2 check tiles | Answers the checks | Current picture |
| 3 System design | Offer the two paths, review, improve | Proposes or picks, then decides | Proposed design, Scenarios, Standards, Risks |
| 4 Code design | Map the layers, review placement and reuse | Proposes or picks, then decides | Code design |
| 5 Spec | Fill the plan and the log, ask for approval | Approves | Build plan, Test plan, Design log, then Final |

**Step 1 – Problem.** If the developer hasn't already described the feature, ask them to, in
their own words. Then close the gaps with tiles, one topic per question: who uses it, what is in and out of scope, edge
cases, limits, and existing behaviour that must not change. When you can state the problem in 5
lines or fewer, show it and ask: *Looks right / Change something*. Then create the artifact.

**Step 2 – Current picture.** Ask whether there is existing code. If there is, read it and
explain how this area works today: the layers, **the APIs involved (method, path, what it does,
file)** and the files that matter. Then ask 1–2 multiple-choice check questions, with a "Skip"
option, about how it works. If an answer is wrong, explain the right one and name the file.

**Step 3 – System design.** Ask *"Design approach?"* with the options *I have one in mind* and
*Recommend options*.
- **They have one:** they explain it. Ask follow-up tiles only where something is missing.
- **Recommend:** put 2 options with simple trade-offs into the artifact, with diagrams if they
  ask for detail. They pick one or mix them.

Then review the chosen design using **references/review.md**. If the review shows that the
problem statement was wrong or incomplete, go back to Step 1 and update it. Write the improved
design into the artifact following **references/artifact.md**: an overview diagram, then one
diagram per flow. Ask: *Final system design OK? Looks good / Change something*.

**Step 4 – Code design.** Follow **references/code-design.md**. Offer the same two paths, review
the result, and write the section, including the *why* behind each placement.

**Step 5 – Spec.** Fill in the build plan, test plan and design log. Ask for approval. When the
developer approves, set the status to Final and give them the link. The spec is ready to hand to
any model or agents for building.

Use **references/standards.md** in Steps 3 and 4.

## Red flags: stop and correct

- You are about to write "I'd suggest…" before the developer chose "Recommend options".
- You are asking a question with no options, or several questions in one paragraph.
- You are putting a second `AskUserQuestion` call in the same reply.
- A finding is about naming, style or formatting.
- You are about to cite an RFC section you have not opened.
- You are writing implementation code, or starting to build.
- You are adding chat history to the artifact, or creating a second artifact.
