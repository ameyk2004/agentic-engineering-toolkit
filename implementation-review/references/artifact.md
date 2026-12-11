# The review artifact

There is one artifact per review, titled **"&lt;Feature&gt; — Review"**. It is updated as the
review goes, so it is always the current state.

## Setup

- Before the first publish in a session, read the claude-artifacts `guide` on these topics:
  `pages`, `design` and `diagrams`.
- Keep the working copy at `~/.claude/implementation-review/<feature-slug>/index.html`. Store
  the slug and latest version in `artifact.json` beside it.
- **Use the same look as design-discussion, by copying, never retyping.** Start with a file
  copy (`cp`) of `../design-discussion/assets/design-template.html` (relative to this skill's
  base directory) to the working copy. In the copy, change only the `<title>`, the
  `claude:search` meta and what is inside `<body>`: replace the body with the sections below,
  reusing its classes (`band`, `wrap`, `panel`, `cols`, `diagram`, `stack` tables, `tag`,
  `chip`, `layers`, `risk`). Never rewrite the `<head>`, `<style>` or `<script>`: one dropped
  `<style>` tag makes the whole page show its CSS as text.
- **Check before every publish.** Run `python3 ../design-discussion/scripts/check_page.py
  <working copy>` (relative to this skill's base directory). Fix every problem it prints. Never
  publish a page that fails the check.
- The first publish uses `publish_files` with a title and icon. Later updates use
  `publish_files` with the slug and the latest version.
- **If the developer says the page looks broken,** or shows CSS or code as text: run the check,
  fix what it finds, publish again, and give the link again before going on.

## Sections, in this order

| # | Section | Contents |
|---|---|---|
| 0 | Header | Title, branch → base, link to the design artifact (if any), verdict (*In review / Ready / Needs fixes*), progress through the commits (for example "3 of 5 reviewed"), and a section nav |
| 1 | Design check | Table: planned item, status (*Done / Missing / Different / Extra*), commit, note. Omit this section if there is no design. |
| 2 | Commit map | Table: #, short hash, message, purpose in plain words, structure note (blank if fine) |
| 3 | Commit cards | One card per commit (see below) |
| 4 | Findings | Table: #, tier, finding, commit and file, found by (*You / AI / Both*), decision (*Fix after review / Accept / Discuss*), status |
| 5 | Summary | The developer's three answers (what changed, why it is safe, what happens if it is wrong), plus "Where my understanding changed" |

## The commit card (most important)

Fill one per commit, in this order:

1. **Commit message:** the full message in a `pre` block, with the short hash and a one-line
   verdict on the message: clear, or what is missing.
2. **Flow diagram:** the scenario flow this commit is part of, with **this commit's part
   highlighted** in the brick accent and the rest faded. Draw it as inline SVG, following the
   design-discussion diagram rules:
   - a sequence diagram for who calls whom
   - a chain of gates for a series of checks
   - a decision chart for branching
   - a layer map for structure

   Label every arrow. When several commits share one flow, redraw it on each card with that
   commit's part highlighted.
3. **What this adds or changes:** one paragraph in plain words, covering the behaviour before
   and after, and why.
4. **Reading order:** a numbered list following `review-guide.md`. Each item gives the layer
   tag, the file and function, and the *look for* pointer.
5. **Findings:** two short lists side by side, *You* and *AI*. Fill them in after the developer
   has shared their notes; until then, show "Your turn".

## Rules

- Write no implementation code in the artifact. A short excerpt of up to about 6 lines is
  allowed when a finding needs it.
- Leave out the chat transcript.
- Keep each card readable in about 2 minutes. Cut prose, never findings.
