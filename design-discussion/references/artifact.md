# The design artifact

There is one artifact per design discussion, titled **"&lt;Feature&gt; — Design"**. It holds the
current agreed design, and it becomes the spec.

## Setup

- Before the first publish in a session, read the claude-artifacts `guide` on these topics:
  `pages`, `design` and `diagrams`.
- Keep the working copy at `~/.claude/design-discussion/<feature-slug>/index.html`. Store the
  artifact's slug and latest version in `artifact.json` beside it, so a later session can pick
  the discussion up again.
- **Copy the template, never retype it.** Start with a file copy of
  **`assets/design-template.html`** to the working copy (`cp`, not reading and rewriting it).
  It is an approved, fully filled example. In the copy, change only the `<title>`, the
  `claude:search` meta and what is inside `<body>`: keep its section structure and class names,
  replace all of its content, and delete the "Sample design…" line. Never rewrite the `<head>`,
  `<style>` or `<script>`: one dropped `<style>` tag makes the whole page show its CSS as text.
- **Check before every publish.** Run `python3 <this skill's base directory>/scripts/check_page.py
  <working copy>`. Fix every problem it prints and run it again. Never publish a page that
  fails the check.
- Make every change in the working copy, check it, then publish the file. The first publish uses
  `publish_files` with a title. Later updates use `publish_files` with the slug and the latest
  version. Use `edit_version` only for a few words of body text, never near the `<head>`.
- **If the developer says the page looks broken,** or shows CSS or code as text: run the check
  on the working copy, fix what it finds (usually a missing `<style>` tag), publish again, and
  give the link again before going on.

### No artifact tool?

If no `publish_files`, `edit_version` or claude-artifacts `guide` tool is available, do not stop.
Copy the template to `docs/design/<feature-slug>.html` in the repo (create the folder if
needed). Skip the guide reading and the `artifact.json` file. After every step, update that file
in place and run the check on it, and tell the developer the path so they can open it in a browser. The sections, the
template and the lifecycle below stay exactly the same.

## Lifecycle

| When | What changes |
|---|---|
| End of Step 1 | Create the artifact: header (status **Draft**) and Problem. Every other section shows a panel saying "Not yet discussed". Then introduce it in the chat (SKILL.md, "Introducing the design page"). |
| End of Step 2 | Current picture |
| During Step 3 | Recommended options, if asked for. Then Proposed design, Scenarios, Standards, Risks. |
| Step 4 | Code design. Status becomes **In review**. |
| Step 5 | Build plan, Test plan, Design log. On approval, status becomes **Final**. |

Every update also refreshes the "Discussion" progress strip and the "Last updated" date.

## Sections, in this fixed order

| # | Section | Contents | Size cap |
|---|---|---|---|
| 0 | Header | Title, a summary paragraph of the final design, and facts: status, repo, date, decided by, progress strip | 1 paragraph |
| 1 | Problem | Agreed problem, In scope, Out of scope, Not decided yet (the open questions; leave it out when there are none) | 4 panels |
| 2 | Current picture | Layer stack of today's code, and the table of APIs involved | 1 diagram + 1 table |
| 3 | Proposed design | An overview diagram with flow brackets. Then for each flow (A, B, C…): a diagram, "What happens", "What can go wrong". Then Key choices and Rejected. Under Key choices, a trade-off table for each open question: option, what it means, cost and risk, how hard to change later, suggested default. | 1 diagram per flow |
| 4 | Scenarios | 3–5 cards: normal, edge, failure, security. Each card is about 3 steps plus its outcome. | 5 cards |
| 5 | Code design | The 7 parts from `code-design.md` | — |
| 6 | Standards | Table: standard, section, how we follow it, Checked / To verify | — |
| 7 | Risks & caveats | Must fix and should fix, each with "Fixed:", then the remaining caveats | — |
| 8 | Build plan | Parallel waves, then a table: #, task, files, needs, commit message, done when. Then the build rules line. | — |
| 9 | Test plan | Cards: ID, title, tag (the scenario or risk it covers), and a short paragraph that ends in "**Verify:** …" | 1 per scenario and per must-fix |
| 10 | Design log | Version cards (v1 is the developer's first proposal, then v2…, then Final), then the decision table: #, decision, options considered, why, changed from, decided by | — |

The main sections should take about 5 minutes to read. Cut prose, never facts or decisions.

## Diagrams

Diagrams are hand-written inline SVG, as in the template. Mermaid does not render. Start with a
generic overview, then draw one diagram per flow, choosing the form that fits it:

- **Who calls whom, in order:** a sequence diagram with lanes
- **A series of checks:** a chain of gates, each with a "fails" path to a reject bar
- **Branching logic:** a decision chart
- **Structure:** a layer map

Label every arrow. Use the brick accent only for parts that are security-critical or new.

## Build plan rules

These rules go in the artifact for whoever builds it:
- One task is one logical commit.
- Tasks in the same wave touch different files, so parallel agents can run them at the same time.
- A refactor is its own task, never mixed into a feature task.

## "Decided by" values

Use exactly one of: `You`, `You chose from N options`, `You, after review`, `Open, default used`.
An open question that the developer settles later moves to one of the first three.

## Never put in the artifact

- The chat transcript
- Narration of AI suggestions that were rejected (the Decision log's "Options considered"
  covers them)
- Implementation code (interfaces only)
- A second artifact for the same discussion
