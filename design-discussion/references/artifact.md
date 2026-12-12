# The design artifact

There is one artifact per design discussion, titled **"&lt;Feature&gt; — Design"**. It holds the
current agreed design, and it becomes the spec. It reads like a design document: a sidebar of
sections on the left, one page on the right.

## Setup

Work only on the page's content, never on its CSS or script. A script builds the full page.
`$S` below is this skill's base directory.

- Before the first publish in a session, read the claude-artifacts `guide` topic `pages` (the
  server asks for it). Skip the `design` and `diagrams` topics: the template is the design and
  the diagram rules are below.
- The working folder is `~/.claude/design-discussion/<feature-slug>/`. Store the artifact's
  slug and latest version in `artifact.json` there, so a later session can pick the discussion
  up again.
- **Start:** `cp $S/assets/design-start.html <folder>/body.html`. It holds only what goes inside
  `<main>`, in its Step 1 state: fill in every `{{…}}`. Never read `assets/design-template.html`
  whole (it is about 60 KB). For a worked example of one section, read only that section, between
  its numbered comments, for example `sed -n '/<!-- 4 SCENARIOS/,/<!-- 5 CODE/p'`.
- **Build:** `python3 $S/scripts/page.py $S/assets/design-template.html <folder>/body.html
  --title "<Feature> — Design" --search "<two or three plain sentences on what the page is>"`.
  It writes `index.html` beside it, with the template's head and sidebar. Later builds need no
  `--title` or `--search`.
- **Change:** edit `body.html` with small, targeted edits. Read only the section you are
  changing, never the whole file again. Then build again.
- **Check before every publish.** Run `python3 $S/scripts/check_page.py <folder>/index.html`. It
  compares the page with the template, checks every tag, diagram, link and leftover `{{…}}`,
  and, when Chrome, Chromium or Edge is installed, renders the page and saves `check-page.png`
  beside it. Fix every problem in `body.html`, build and check again. Look at the screenshot on
  the first publish and whenever a diagram or a new kind of block was added; skip it for
  text-only edits. Never publish a page that fails the check.
- **Publish** `index.html` with `publish_files`: the first time with a title, later with the slug
  and the latest version.
- **Read it back after every publish.** Call `read_artifact` with the slug and `limit: 1`. Its
  `total_lines` must match the line count the check printed, give or take one. If it doesn't,
  the page arrived cut off: publish again.
- **If the developer says the page looks broken,** or shows CSS or code as text: build, check,
  publish again, and give the link again before going on.

### No artifact tool?

If no `publish_files` tool is available, do not stop. Use `docs/design/<feature-slug>/` in the
repo as the working folder (create it if needed) and skip the guide and `artifact.json`. After
every step, build and check, and tell the developer the path of `index.html` so they can open it
in a browser. Everything else stays the same.

## The page shell

`page.py` keeps the template's shell; `body.html` is only the content inside `<main>`.

- **Sidebar:** `<nav class="toc" aria-label="Contents"></nav>` stays empty. The page builds it
  from the sections: the feature name, "Design spec", the status label, the progress bar, then
  one link per section. Never write links into it.
- **`<main class="paper" data-kind="Design spec">`** holds the header and the sections.
- **Header** (`<header class="doc-head">`): the `<h1>` is the feature name only. Under it, a
  `summary` paragraph of the design in two or three sentences, then the facts row
  (`<dl class="meta">`):
  - **Status:** `<span class="tag t-reuse">Draft</span>`, `<span class="tag t-ext">In
    review</span>` or `<span class="tag t-ok">Final</span>`
  - **Progress:** `<dd data-step="N" data-steps="5">Step N of 5</dd>`; the sidebar bar reads
    these two numbers
  - **Repo** and **Last updated**
- **Every section** is `<section id="…">` with an `<h2>` holding the section's name ("Problem",
  "Current picture"…), then `<p class="point">` with its main point in one sentence, then the
  content. The sidebar uses the `<h2>` as the link text.
- **A section not discussed yet** is `<section id="…" class="pending">` with its `<h2>` and one
  `point` line, such as "Not discussed yet. Comes in step 3." Nothing else. The sidebar shows it
  greyed out.

## Building blocks

Use only these; the check rejects any other class and any `style=""` outside a diagram.

| Block | Markup | Use for |
|---|---|---|
| Plain text | `p`, `ul`, `ol`, `h3` (a part of a section), `h4` (a small heading) | Most prose. No boxes around it. |
| Two columns | `<div class="cols">` with one `div` per column | In scope / Out of scope, Chosen / Rejected, You / AI |
| Note box | `<div class="callout">` with an `h4` | Only "Not decided yet" and similar notes that must stand out |
| Diagram | `<figure><div class="diagram"><svg …></svg></div><figcaption>…</figcaption></figure>` | Every diagram |
| Table | `<div class="scroll"><table class="stack"><thead>…</thead><tbody>…</tbody></table></div>` | Every table. On phones `stack` turns rows into labelled cards. |
| Code | `<pre>`; `<span class="h">` for a file heading, `<span class="c">` for a comment | Interfaces only |
| Labels | `<span class="tag t-new">` (new, must fix, security), `t-ext` (extend, should fix, failure), `t-reuse` (reuse, normal, edge, caveat), `t-ok` (checked, done), `t-verify` (to verify) | Status and kind |
| Layer stack | `layers` / `layer` / `chips` / `chip` (`new`, `ext`, `dim`), with `arrow` lines between layers | Current picture, Where the change sits |
| Rows | `<div class="rows">`, each `<div class="row"><span class="id">S1</span><div><h4>…</h4>…</div></div>` | Scenarios, tests |
| Waves | `<div class="waves">` of `<div class="wave"><b>Wave 1</b>T1, T2</div>` | Build plan |
| Versions | `<div class="vers">` of `<div class="ver">` | Design log |
| Small text | `<p class="note">` | Captions, legends, "not touched" lines |

## Lifecycle

| When | What changes |
|---|---|
| End of Step 1 | Create the artifact: header (status **Draft**, Step 1 of 5) and Problem. Every other section is a `pending` section. Then introduce it in the chat (SKILL.md, "Introducing the design page"). |
| End of Step 2 | Current picture |
| During Step 3 | Recommended options, if asked for. Then Proposed design, Scenarios, Standards, Risks. |
| Step 4 | Code design. Status becomes **In review**. |
| Step 5 | Build plan, Test plan, Design log. On approval, status becomes **Final**. |

Every update also moves Progress (`data-step` and its text) and the "Last updated" date.

## Sections, in this fixed order

| # | Section | Contents | Size cap |
|---|---|---|---|
| 0 | Header | Title, a summary of the final design, and the facts row | 1 paragraph |
| 1 | Problem | The agreed problem as a paragraph; In scope and Out of scope as two columns; a "Not decided yet" note box with the open questions (leave it out when there are none) | — |
| 2 | Current picture | Layer stack of today's code, and the table of APIs involved | 1 diagram + 1 table |
| 3 | Proposed design | An overview diagram with flow brackets. Then for each flow (A, B, C…): an `h3`, a diagram, "What happens" and "What can go wrong" (`h4` each). Then Key choices: Chosen and Rejected as two columns, and for each open question a trade-off table: option, what it means, cost and risk, how hard to change later, suggested default. | 1 diagram per flow |
| 4 | Scenarios | 3–5 rows: normal, edge, failure, security. Each row is about 3 steps plus its outcome (`p class="end"`). | 5 rows |
| 5 | Code design | The 7 parts from `code-design.md`, each an `h3` | — |
| 6 | Standards | Table: standard, section, how we follow it, Checked / To verify | — |
| 7 | Risks & caveats | Table: level (Must fix, Should fix, Caveat), risk, resolution ("Fixed: …" or "Accepted: …") | — |
| 8 | Build plan | Parallel waves, then a table: #, task, files, needs, commit message, done when. Then the build rules line. | — |
| 9 | Test plan | Rows: ID, title, tag (the scenario or risk it covers), and a short paragraph that ends in "**Verify:** …" | 1 per scenario and per must-fix |
| 10 | Design log | Version columns (v1 is the developer's first proposal, then v2…, then Final), then the decision table: #, decision, options considered, why, changed from, decided by | — |

The main sections should take about 5 minutes to read. Cut prose, never facts or decisions.

## Diagrams

Diagrams are hand-written inline SVG, as in the template. Mermaid does not render. Start with a
generic overview, then draw one diagram per flow, choosing the form that fits it:

- **Who calls whom, in order:** a sequence diagram with lanes
- **A series of checks:** a chain of gates, each with a "fails" path to a reject bar
- **Branching logic:** a decision chart
- **Structure:** a layer map

Label every arrow. Use the brick accent only for parts that are security-critical or new. Give
every `<svg>` a `viewBox` and a `width` equal to the viewBox width, so it shows at its natural
size. Every id in a diagram, such as an arrowhead marker, must be unique on the page: give each
diagram its own (`arA`, `arB`…). Add `class="dim"` to fade parts that are not the point.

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
