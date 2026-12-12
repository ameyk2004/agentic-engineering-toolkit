# The review artifact

There is one artifact per review, titled **"&lt;Feature&gt; — Review"**. It is updated as the
review goes, so it is always the current state. It has the same look as the design page: a
sidebar of sections on the left, one page on the right.

## Setup

Work only on the page's content, never on its CSS or script. A script builds the full page.
`$S` below is this skill's base directory, and `$D` is `$S/../design-discussion`.

- Before the first publish in a session, read the claude-artifacts `guide` topic `pages` (the
  server asks for it). Skip `design` and `diagrams`: the template is the design.
- The working folder is `~/.claude/implementation-review/<feature-slug>/`. Store the slug and
  latest version in `artifact.json` there.
- **Start:** `cp $S/assets/review-start.html <folder>/body.html`. It holds only what goes inside
  `<main>`, in its state after the quick map: fill in every `{{…}}`, and add one commit section
  per commit. Never read `assets/review-template.html` whole (about 45 KB). For a worked
  example of a filled commit or the walk, read only that section, between its numbered comments,
  for example `sed -n '/<!-- 5 COMMIT C3/,/<!-- 6 COMMIT/p'`.
- **Build:** `python3 $D/scripts/page.py $S/assets/review-template.html <folder>/body.html --title
  "<Feature> — Review" --search "<two or three plain sentences on what the page is>"`. It writes
  `index.html` beside it. Later builds need no `--title` or `--search`.
- **Change:** edit `body.html` with small, targeted edits, reading only the section you change.
  Then build again.
- **Check before every publish.** Run `python3 $D/scripts/check_page.py <folder>/index.html`. It
  compares the page with the template, checks every tag, diagram, link and leftover `{{…}}`,
  and, when Chrome, Chromium or Edge is installed, renders it and saves `check-page.png` beside
  it. Fix every problem in `body.html`, build and check again. Look at the screenshot on the
  first publish and whenever a diagram was added; skip it for text-only edits. Never publish a
  page that fails the check.
- **Publish** `index.html` with `publish_files`: the first time with a title and icon, later with
  the slug and the latest version.
- **Read it back after every publish.** Call `read_artifact` with the slug and `limit: 1`. Its
  `total_lines` must match the line count the check printed, give or take one. If it doesn't,
  the page arrived cut off: publish again.
- **If the developer says the page looks broken,** or shows CSS or code as text: build, check,
  publish again, and give the link again before going on.

## Reviewed ticks

The *Reviewed* box on each commit lets the developer tick it on the page. The page saves the
ticks in its own storage, so they survive a republish and you can read them:
- Right after the first publish, call `read_declaration` for the slug, then
  `declare_capabilities` with `{"db": {}}` and the version it returned. Store the version this
  returns in `artifact.json`: it is now the latest version.
- Before each commit, call `db_list` with the slug and the collection `reviewed`. Each document's
  id is a `data-review` key, and its data says `done: true` or `false`. A tick on the page wins
  over the `checked` you wrote.
- If declaring fails, or there is no artifact tool, the ticks stay in the developer's browser
  only: go by what they say in the chat.

## The page shell

`page.py` keeps the template's shell; `body.html` is only the content inside `<main>`.

- **Sidebar:** `<nav class="toc" aria-label="Contents"></nav>` stays empty. The page builds it
  from the sections, with each commit nested under the commit map and a box that is ticked when
  the commit is reviewed. Never write links into it.
- **`<main class="paper" data-kind="Implementation review">`** holds the header and the sections.
- **Header** (`<header class="doc-head">`): the `<h1>` is the feature name only. Under it, a
  `summary` paragraph of where the review stands in two or three sentences, then the facts row
  (`<dl class="meta">`):
  - **Verdict:** `<span class="tag t-ext">In review</span>`, `<span class="tag t-ok">Ready</span>`
    or `<span class="tag t-new">Needs fixes</span>`
  - **Progress:** `<dd data-step="N" data-steps="M">N of M reviewed</dd>`, where M is the number
    of commits plus one for the end-to-end walk. The page recounts it from the *Reviewed* boxes.
  - **Branch** (`<code>branch</code> → <code>base</code>`) and **Design** (a link to the design
    artifact; leave this item out when there is none)
- Then the **"How to review this branch"** note box, as in the template. Change only the
  journey's name and the number of scenarios in the walk.
- **Every section** is `<section id="…">` with an `<h2>`, then `<p class="point">` with its main
  point in one sentence, then the content. A section not reached yet has `class="pending"` and
  only its heading and one `point` line, such as "Written at the end."
- Use only the building blocks in `../design-discussion/references/artifact.md` (read just its "Building blocks" section), plus the
  heading row with its checkbox below.

## Sections, in this order

| # | Section | Contents |
|---|---|---|
| 1 | Design check (`id="design-check"`) | Table: planned item, status, commit, note. Status is *Done* (`t-ok`), *Missing* or *Different* (`t-new`), *Extra* (`t-verify`), *Decided in build* (`t-reuse`, with the developer's answer in the note) or *Not reviewed* (`t-reuse`). Omit this section if there is no design. |
| 2 | Commit map (`id="map"`) | Table: #, short hash, message, purpose in plain words, structure note (blank if fine) |
| 3 | One section per commit (`id="c1"`, `"c2"`…) | See below |
| 4 | End-to-end walk (`id="walk"`) | See below |
| 5 | Findings (`id="findings"`) | Table: #, tier, finding, where (commit, file and function), found by (*You / AI / Both*), decision (*Fix after review / Accept / Discuss*), status |
| 6 | Summary (`id="summary"`) | The developer's three answers (what changed, why it is safe, what happens if it is wrong), plus "Where my understanding changed" |

## A commit section (most important)

`<section id="c3" class="child" data-toc="C3 Sign in by identity">`. `child` nests it under the
commit map in the sidebar, and `data-toc` is its sidebar label: the commit number and a short
name. The commit being reviewed now also has `current`. Fill it in this order:

1. **Heading row** with the checkbox:
   `<div class="h2row"><h2><span class="id">C3</span>Sign in by identity</h2><label class="check"><input type="checkbox" data-review="c3-c51d9e0">Reviewed</label></div>`.
   `data-review` is the commit number and short hash, in letters, digits and dashes only. Add
   `checked` once the commit is done in the chat.
2. **Point:** what the commit does, in one sentence.
3. **Facts row:** hash, files changed, lines added and removed.
4. **Commit message:** the full message in a `pre` block, then a `note` with a one-line verdict
   on the message: clear, or what is missing.
5. **Flow diagram:** the scenario flow this commit is part of, with **this commit's part
   highlighted** in the brick accent and the rest faded with `class="dim"`. Draw it as inline
   SVG, following the design-discussion diagram rules:
   - a sequence diagram for who calls whom
   - a chain of gates for a series of checks
   - a decision chart for branching
   - a layer map for structure

   Label every arrow. When several commits share one flow, redraw it in each with that
   commit's part highlighted, and give each copy its own marker ids.
6. **What this changes** (`h4`): one paragraph in plain words, covering the behaviour before and
   after, and why.
7. **Reading order** (`h4`): a table of #, File, Function, How, Look for, following
   `review-guide.md`. Below it, a `note` naming the test files left out.
8. **Findings** (`h4`): *You* and *AI* as two columns. Until the developer has shared their
   notes, show a "Your turn" note box instead.

A commit not reached yet keeps its heading row (with the checkbox, so the developer can tick it
if they review it on their own), gets `child pending`, and has one `point` line: "Not reviewed
yet. Comes after C4."

## The end-to-end walk

Heading row with `data-review="walk"`, then a `point` line. For each of the two scenarios, an
`h3` ("S1 New user signs up") and a table of #, File, Function, From (the commit, or *Existing*
for unchanged code), Look for. Until the last commit is reviewed, it keeps its heading row and
checkbox, gets `class="pending"`, and has one `point` line: "Comes after the last commit."

## Rules

- Write no implementation code in the artifact. A short excerpt of up to about 6 lines is
  allowed when a finding needs it.
- Leave out the chat transcript.
- Keep each commit section readable in about 2 minutes. Cut prose, never findings.
