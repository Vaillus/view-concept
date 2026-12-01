---
name: triage-code
description: >-
  Review a part of the codebase that was written quickly in the view-concept
  page, decide what stays, and restructure it: map the scope, give each item a
  triage verdict and its destination, have the user approve the triage, then
  either apply it on the current branch or split the work into batch PRs that
  are reviewed one by one. Use when the user wants to clean up, triage or
  restructure vibe-coded or experimental code — "help me decide what to keep
  in X", "triage this folder", "clean up X before I PR it", "refactor this
  module", invokes /triage-code.
argument-hint: "[the files or folder to review]"
---

# /triage-code

Triages existing code in the view-concept page (the `view-concept` command):
a model of what the scope is, a verdict for each item of it, approved by the
user, then agents or PRs that apply the verdicts, and a check of the result.
You write the plan and the sections yourself.

The code to refactor is whatever the user typed after the command name.

The terminal is a bad place to read a review: every new message pushes it
further up the scrollback. So the plan and the sections live in the page, and
the terminal only drives the conversation. The user reads in the page, and
sends comments on selected passages back to this session in batches.

A **session** is the review, stored as plain files in
`~/.view-concept/sessions/<slug>/`. You write the plan and the sections; the
page re-renders within a second of each write; you never touch the page
itself.

If `view-concept` is not on the PATH, install it with `uv tool install
git+https://github.com/Vaillus/view-concept` (ask first if the harness
requires approval for commands).

## The flow

1. **Setup**: open the session and the page, arm the comment channel.
2. **Scoping**: settle the scope and read the code, asking the user in the
   page; « Write model » ends it.
3. **The modeling part**: the outline and the lexicon, approved by the user,
   then the sections and the vocabulary audit.
4. **The triage**: one refactor section per item, with its verdict and
   destination, approved by the user (« Approve model »).
5. **Small or big refactor**: the verdicts applied on the branch, or batch
   PRs planned.
6. **Closing.**

The user owns the repository and the goal is fixed (decide what stays, and
restructure it): never ask their level, their goal, or whether they know a
prerequisite.

## Setup

**On a computer with a session host**, the session is not created here. The
**session host** is the machine whose server holds the sessions and runs
their agents; a computer hands its requests off to it when its
`VIEW_CONCEPT_HOST` holds the host's page address. Check first: `echo
"$VIEW_CONCEPT_HOST"`. Empty: this machine keeps its own sessions, go on
below. An address: run no `new`, and hand the request off:

```bash
view-concept handoff triage-code "<the user's request, verbatim>" --repo <repo root>
```

The host starts an agent on this skill, in its own clone of the repository,
on the branch and at the commit this computer pushed. Tell the user the
address the command prints, where the session appears within a minute, and
stop: that agent drives the session, and you arm no comment channel. When
the command refuses, give the user its message as it is and stop; commit or
push nothing yourself. The message lists every problem it found, each with
the command that fixes it. A problem of this computer (uncommitted changes,
a branch not pushed) is fixed here; a problem of the host (a clone it could
not make, a checkout with changes of its own) names a command to run on the
host, which you cannot reach: hand that command to the user. When the user
then asks you to push, run the push the message gives, never a forced one: a
branch that diverged from its remote branch (after a rebase) goes up under a
new name, `git push -u origin HEAD:<branch>-2`, unless the user asks for the
forced push themselves. A request to resume an existing session gets the
same answer: its agent runs on the host.

The slug is a short kebab-case name of the scope.

```bash
view-concept new "<title>" --slug <slug> --initial-request "<the user's request, verbatim>" \
    --kind code --repo <repo root> --workflow triage-code [--link <other slug> ...]
view-concept open <slug>          # starts the server if needed, shows the page
```

`--link <slug>`, once per other session the user's request names (by its slug
or its page address, `/s/<slug>`), links this session to it: when session
notes are on (`VIEW_CONCEPT_SESSION_NOTES` names a folder of the user's
Obsidian vault), `new` writes this session's note there, with a wikilink to
each linked session. When they are off, `--link` does nothing. A session the
user asks to link later takes `view-concept note <slug> --link <other slug>`:
in a terminal message, in a comment, or in the side thread a comment comes
from (the comment ends with `(from side thread t3: threads/t3.json)`; read
that file when the comment points to the discussion rather than saying it).
A user who names the other session by its title rather than its slug: find
the slug with `view-concept list`.

The workflow makes the page use triage-code's verdicts. The page runs side
threads on the agent you are. Claude Code and Codex are detected; any other
agent (Jazz, …) adds `--agent jazz --agent-name <your own agent name>` to `new`
and to every later `open`. After resuming in a new conversation, run
`view-concept open <slug>` again: it records the current conversation as the
one side threads fork from. `view-concept pending <slug>` lists the comments
still open.

Then arm the comment channel and run `view-concept status <slug> scoping`.

## The comment channel

The user's comments reach you as **batches**, written by the page to the
session's inbox file. Two commands read it; use the first your harness
supports, and stay on it for the whole session.

- **Background stream**, for a harness with a background-monitor tool
  (Claude Code's `Monitor`): run `view-concept watch <slug>` under it
  (`timeout_ms: 1800000`, description `view-concept comments for <slug>`).
  Each printed batch arrives as an event. A monitor expires after 30 minutes:
  when its expiry notice arrives, arm it again with the same command and
  write nothing in the terminal. Always re-arm, however long the silence.
- **Blocking wait**, for every other harness: after each turn's work, run
  `view-concept wait <slug>`. It blocks until the next batch, prints it, and
  exits; with no batch within `--timeout` seconds (default 540) it exits with
  code 3 and prints nothing: call it again at once, with no message to the
  user. Never end your turn while the user may still send comments. A harness
  that caps a command's duration: pass `--timeout` below that cap.

Both resume from a persisted cursor, so nothing is lost or repeated, and both
write the heartbeat from which the page shows whether you are listening.

**The end-of-run record.** The page's batch indicator reads « processing »
from the moment the user sends a batch until you record that you finished
it, then « done ». Once you have finished processing a batch (the last run
you started for it has ended and you gave its report, or your own work on
it is done), run `view-concept done <slug> <batch id>`, the id its header
printed (`b4`). Batches queued and handled by one run: name the last of
them. Record it for every batch, also one that starts no run (« Stop
grill », a batch you answer yourself), and never before the run ends. While
the indicator reads « processing », the page locks the user's inline edits
(see **Inline edits**): a batch you never record keeps them locked.

## Scoping

### Scope

The **scope** is the files the user points at (a folder, a module, a list of
scripts), plus one sentence on what is not reviewed: sibling folders, shared
libraries the scope imports, callers outside it. Ask for the scope when the
argument does not give it. Write the boundary sentence in the proposal section
of the modeling part.

### Ground it

Read the repo's docs first (README files, a `docs/` folder, module
docstrings), then, for every file of the scope:

1. its imports, and who imports it, inside and outside the scope;
2. what it reads and writes: files, folders, tables, and which of them are raw
   inputs and which are outputs of another item;
3. its git history: which commit introduced it, and whether a later commit
   supersedes it (`git log --follow -- <path>`);
4. what uses it: entry points, commands, the scripts in `pyproject.toml` or a
   Makefile, CI, tests.

Code that nothing in the repo calls may still be run by hand. Ask the user
rather than guess: one question listing every such file, before the triage.

### Questions in the page

Do not skip scoping: scope the refactor before the modeling part is written.
Every question you put to the user goes to the page (see **Agent questions**),
never to the harness's terminal question tool: the scope, the code nothing
calls, and whatever the reading left open. Ask every question you judge
relevant, the frontier first. A question whose answer would not change what
you write is not worth asking; one the code or a command can answer is not
one for the user. Then end your turn, listening, and handle each answer batch
as it arrives: ask the questions it opens.

**End of scoping.** Scoping ends when the user ends it, never when you judge
you have enough: a batch with `action: plan` (« Write model » in the scope
block), or « go ahead » in the terminal. Treat every question still open as
skipped (after « Write model », the page has already marked them so), except
a section question whose section is not written yet: it stays open, to be
answered at the end of its section once written. Then
write the outline and the lexicon in the same turn. When every question is
answered and you have none left to ask, end with `view-concept status <slug>
scoping --done`, say so in one terminal line and wait for the user to end
scoping.

## The modeling part — what the scope is

### Outline and lexicon

Run `view-concept status <slug> planning`.

**The reader** is the user, who asked for the triage. What they stated is
**known**: the initial request, their answers, their comments, the terminal
messages. Never explain back what is known: refer to it in a few words and
spend the text on what is new to them, which here is mostly the code itself
(what it does, what reads what, what nothing reads), since the scope was
written quickly and its author has forgotten how it works. The problems they
gave as the reason for the triage are known; the problems the code shows
that they did not name are not.

The outline starts with this skeleton, in this order:

1. **Today.** The scope on one real example: a script run with its output, a
   file it writes, a chain of imports. Only the vocabulary the code has.
2. **What goes wrong.** The problems the example shows, in the user's terms:
   duplicated logic, a file doing several jobs, code nothing reads, a module
   in the wrong place. The problems the request already names get one line
   each; the section spends its text on the ones it does not.
3. **The proposal.** A mockup of the triage (the review table with a few of
   the real items, their verdicts and, in the big case, their batch) and a
   Mermaid diagram of the flow. Give the scope's boundary sentence here.
4. **One section per shared concept**: a concept that several items of the
   scope implement, such as « a sweep runs one evaluation over a grid of
   thresholds ». These are the lexicon entries, and they are what merge
   verdicts rest on.

Each outline entry is `{"id": "s1", "title", "earns"}`, `earns` saying in
one sentence what the section gives the sections after it: the user reads it
in the page's outline, and `view-concept plan` refuses one over 200
characters. The lexicon has one entry per term
the sections will use, `{"term", "section", "definition", "tip"}`: the
section that introduces it (its **home section**), the one-line definition
you will give there, and the hover text (written with the section).

The lexicon is a contract in both directions: every term in it is introduced
in its home section and used freely after, and **every technical term in the
sections is in the lexicon**. A term you are about to write that is not in it
gets added with a definition, or the sentence goes. When a term's natural
definition point comes later than its first use, the outline is wrong:
reorder it, do not patch it in prose.

Write them with `view-concept plan <slug> <file>` (or `-` for stdin), the
file being `{"outline": [...], "lexicon": [...]}`, either key alone when only
one changes. Each key replaces the whole list. Never edit `plan.json` by
hand: it holds the initial request, the repo and the workflow too.

Section ids are stable: when you reorder, keep each section's id and change
its position. The page anchors the user's comments to ids.

**The precedence rule.** Every text about a term (its introducing prose, its
`definition`, its `tip`) uses only terms whose home section is at or before
its own. When it needs a later term, reorder the outline or say the idea in
plain words; never point ahead (« see section 7 »). A term spelled like a
common word counts as used wherever the word appears. A **forward reference**
is a `definition` or `tip` that uses a later term; an **early use** is a term
in the prose of a section placed before its home section.

**The lexicon texts.** The page shows a term's `tip` when the reader hovers
any use of it, and falls back to `definition` without one. Write both for
someone who has read the sections in order up to the home section and nothing
after. Both obey the precedence rule, carry no location details (a file, a
key, a section number: those go in the home section's prose, as citations),
and do not repeat what other entries define.

### Plan approval

In one terminal line, say what the plan covers, and put one or two sentences
in `revision` of `plan.json` (the page shows it above the outline) on what
the scoping answers changed. Run `view-concept status <slug>
awaiting-approval` (the page shows « Approve plan ») and stop. Write the
sections only after the user replied: a terminal message, or a batch with
`action: approve-plan`. Anything the user says about the plan binds it.

### The sections

Each section goes to `sections/<id>.md`, in outline order: Markdown, no
heading of its own (the page renders the title), ```` ```mermaid ```` for
diagrams. Run `view-concept status <slug> writing` once, before the first:
it names no section on a first pass, and each section a later run rewrites
(`--section <id>`, repeated); the page reads from the files which section is
being written and how many are done. In the terminal, one line saying the modeling part is written, never the
prose.

- **Citations are required.** Every claim about the code cites where it is
  true, as inline code: `` `src/pkg/store.py:118` `` (path relative to the
  repo root, `:line` or `:start-end`). The page turns each citation into a
  link to the file. A claim you cannot cite is a claim you have not checked:
  check it or cut it.
- **One point, got quickly.** Each section makes one point, and the reader
  should get it quickly: the fewest words that carry it, and a visual wherever
  the point can be shown (see **The visual rule**). When a section has to
  carry more than one point, or its visual has to hold several ideas at once
  to fit, split it into sections, one point each, rather than condensing:
  place each new section where it belongs in the outline, and say so.
- **Short.** Each section gives its core in eight lines of prose or fewer, in
  full sentences, never in bullet fragments; a table or a diagram replaces
  prose where it can. Before showing the modeling part, count the lines of
  prose of every section (tables, code blocks and diagrams don't count) and
  cut any over eight.
- **Never tell the user back what they told you.** What is known (see **The
  reader**) is referred to in a few words, never explained. A sentence the
  user could have written themselves before the triage is cut. Lead each
  section with what is new to them, in its first sentence.
- **Honour the lexicon**, and write each term's `tip` with its home section.
- **Mechanism before abstraction.** Show a concept on the real example of the
  first sections before stating it in general. Never let a metaphor stand in
  for a mechanism you can show.
- **Say why the concept earns its name**: what it lets the user see, predict
  or decide. One sentence, and none for a concept the user named
  themselves. **Say what it is not**, in a clause, when a
  neighbouring concept could be mistaken for it.
- **A diagram** when the structure is a sequence or a containment that prose
  serialises badly; never one that re-renders a list.
- Write in the language of the initial request, technical terms as the code
  names them. Name a section to the user by its number in words
  (« section 6 »), never by its id (`s6`, `applied`) or `§6`.
- **No provenance in the prose.** A section is about the code and its
  verdict, never about how they were decided: no question id, side thread or
  marker (« (q2) », « Asked for by the user (q8) », « Proposed. ») anywhere
  in its text.
- **Copy rules**, on trial: no aside set off by em-dashes, no « not X,
  but Y », no colon before a punchline, no « worth noting ». They hold in a
  Markdown section as in an HTML one.

### The visual rule: Markdown or HTML

A section may be written as an **HTML section**: `sections/<id>.html` instead
of `sections/<id>.md`. The page draws it in a frame of its own, as claude.ai
draws an artifact: its scripts run, its styles stay inside the frame, and it
can load from the web. The extension alone says the kind; a section has one
file, so delete the `.md` when you switch a section to HTML (`view-concept
check` reports a pair).

- **When.** The user prefers to be shown rather than told: whenever a
  section has something to show, write it as an HTML section. Something to
  show is a mockup of a page or an output (the box as the user will see it), a
  flow over time (a step player through a run), a state machine (a question
  going from open to deferred to answered), a before/after, or a comparison
  the reader can play with (two options side by side). Write a Markdown
  section when the section is an argument, a definition or a rule, with at
  most a small table: a visual that only repeats the prose is not relevant.
  A Mermaid block is for a plain structure in an otherwise prose section (a
  short sequence, a tree), not a substitute for showing the thing itself.
  Never write an HTML block (raw HTML that starts its own paragraph) into a
  Markdown section: `view-concept check` reports it; inline HTML in a
  sentence (`<b>`, `<span>`) is fine.
- **What the file holds.** One self-contained HTML document: its HTML, CSS and
  JavaScript in the file, no heading of its own (the page renders the title).
  Paint with the page's theme tokens, `var(--bg)`, `var(--ink)`,
  `var(--ink-dim)`, `var(--muted)`, `var(--line)`, `var(--raised)`,
  `var(--accent)`, `var(--ok)`, `var(--warn)`, `var(--flag)`, `var(--danger)`,
  `var(--info)`, `var(--alt)` and `var(--mono)` for the font: the frame
  receives them and follows the page's light or dark theme, so never hard-code
  a palette.
- **Width.** The frame is wider than the text column of a Markdown section: up
  to 120 characters of the page's font (about 1000px), narrower in a small
  window, about 340px on the published page's phone layout. Lay figures out to
  use that width (two panels side by side, a long timeline), and make the
  section read in a 340px frame too, with nothing cut off and no sideways
  scroll but a table's own: a row of panels sets a minimum width per column
  (`repeat(auto-fit, minmax(min(100%, 16rem), 1fr))`), never a column count.
  Prose keeps the page's text width, and the frame sets it: write a paragraph,
  list or quote as `<p>`, `<ul>`, `<ol>` or `<blockquote>` straight in the
  `<body>`, and a caption as a `<figcaption>` (inside the `<figure>` it
  captions); the frame caps each at 78 characters and centres it, as in a
  Markdown section. Text in a `<div>` of your own runs the frame's full width.
- **Base style.** The frame gives every section the Markdown section's font
  (`var(--mono)`), size and line height, three named sizes, `var(--fs-body)`
  (14px), `var(--fs-small)` (12px) and `var(--fs-label)` (11px), and the table
  look to every table (borders, a header fill, small text, a sideways scroll
  when wider than the frame). Set no body size or table style of your own; a
  rule you write still wins over the base style, property by property.
- **Component kit.** The base style defines these classes in every frame:
  reuse them instead of inventing your own, so repeated siblings share one
  class.
  - `.label`: a small uppercase, letter-spaced label; it may open a panel, a
    pair's child or a callout.
  - `.chip`: an inline tag on a neutral fill.
  - `.panel`: a block on a fill, with no border.
  - `.pair`: a before/after, `<div class="pair"><div class="before">…</div>
    <div class="after">…</div></div>`, before always first (left, or above
    once the columns wrap).
  - `.steps`: an ordered timeline, `<ol class="steps"><li>…</li></ol>`.
  - `.callout`: a left bar on a light fill, for a verdict.
  - `.defaults`: the defaults taken, closing a section: a `.label` header,
    then one `<p>` per default, ruled apart:
    `<div class="defaults"><div class="label">defaults taken</div><p>…</p></div>`.
  - `.tabs`: alternatives, one panel shown at a time. The n-th `.tab` shows
    the n-th `.tab-panel`; the others carry `hidden`:

    ```html
    <div class="tabs">
      <div class="tab-row">
        <button class="tab" aria-selected="true">Option A</button>
        <button class="tab">Option B</button>
      </div>
      <div class="tab-panel">…</div>
      <div class="tab-panel" hidden>…</div>
    </div>
    ```

    Write no script: the frame runs the tabs, and opens the tab or
    `<details>` that holds a passage a comment, a side thread or a change
    points to.
- **Design rules.**
  - Short table cells (a name, a number, a few words), and code references
    (`path:line`, a function) in one column of their own.
  - A border, a fill or a shadow only on the element that must stand apart:
    on every block, nothing stands apart.
  - Metadata (a status, a kind, a column name) in a `.label`.
  - No table for a layout: a to-do list or a grid of panels is a list or a
    grid of `<div>`s, since every table reads as a data table.
  - Only the three named font sizes.
  - Siblings spaced with their container's `gap`, never a margin per child.
  - Numbers only where the order is real: a number, a label above a heading
    or a divider says something true about the content.
  - Alternatives and long lists in `.tabs` or a `<details>`.
- **Size.** Under 2 MB, embedded media included. Never write a large image or
  video into the file as a data URI: load it from the web or, when you
  produced it yourself (a manim render, a GIF), put it in the section's media
  folder, `sections/<id>/`, and load it by a relative address (`<video
  src="<id>/step-1.mp4">`). The page serves the folder, and the published page
  and the vault export copy it along. `view-concept check` reports a file over
  the limit.
- **Maths.** Write `$…$` and `$$…$$` in the text, as in a Markdown
  section: the frame typesets them with KaTeX. Never inside a tag's
  attribute, nor split by a tag (`$B^<b>2</b>$`).
- **Loading from the web.** Libraries from cdnjs.cloudflare.com,
  cdn.jsdelivr.net or unpkg.com; any other site when the section needs it.
  Either way, a section that loads from the web needs a connection to show.
- **Prose.** No preference: an HTML section may hold prose as well as visuals,
  as an artifact does; choose how much goes there. Know its one cost: text a
  script paints into a `<canvas>` cannot be selected, highlighted or
  underlined, so a figure drawn there is commented as a whole. Everything else
  works as in a Markdown section: term underlines and their tips, change
  highlights, comments and side threads on a passage. Its visible text (outside its scripts and styles) still
  counts for `view-concept check`.

### The audit

Run `view-concept status <slug> audit`, then:

1. `view-concept check <slug>` writes every forward reference and early use
   to `audit.json` (issues `forward` and `early`). Fix each one by the
   precedence rule. One in an inline edit still in its section stays, as
   **Inline edits** says.
   It also prints the section problems, which it does not write to
   `audit.json`: an HTML block in a Markdown section (move it into an HTML
   section), two files for one section, an HTML section over 2 MB, a question
   waiting on a section the outline no longer has (`stale-anchor`: re-anchor
   it with `view-concept anchor`). Fix each one.
2. Re-read every section, but the inline edits still in their section, for
   the words that slipped past the lexicon, and add
   each one to `audit.json` (`[{"term", "section", "issue", "note"}]`, keeping
   the entries `check` wrote), with one of these issues: `undefined` (a
   domain term absent from the lexicon), `metaphor` (a word that names an
   intuition instead of the mechanism), `ambiguous` (an overloaded word whose
   meaning depends on context the reader may not share), `assumes-context` (a
   bare reference to something the text has not introduced).
3. The page underlines each term. Give the count and a one-line list in the
   terminal. Fix only the ones the user agrees on, by the precise term, an
   inline definition or a disambiguating clause, and update the lexicon.

Go on to the triage in the same turn.

## The triage — the refactoring part

The refactoring part comes after the modeling part in the outline. Every
section of it has `"part": "refactoring"`, so the page shows it in the
code tab: one section per item, the findings across items, and, in a
small refactor, the applied changes.

An **item** is one unit of the scope that gets its own verdict: one script,
or several files that share one job you can name (« command and storage »).
Every file of the scope belongs to exactly one item. Where an item's section
is listed in the outline, write its **item fields** under `item`:

```json
{"id": "i3", "title": "command and storage", "part": "refactoring",
 "item": {"files": ["src/pkg/cli.py", "src/pkg/store.py"],
          "verdict": "merge", "implements": ["sweep"],
          "note": "same grid loop as the eval script",
          "relations": [{"to": "src/pkg/server.py", "kind": "imported-by"}],
          "batch": 2}}
```

- `files`: the paths the item covers.
- `verdict`: one of the keys of the `triage-code` list in
  `~/Documents/code/view-concept/src/view_concept/verdicts.yaml` (keep, move,
  split, merge, separate-pr, throw). Read that file for what each verdict
  means; it lists them in the order of the review table.
- `implements`: the shared concepts the item carries, by their lexicon names.
- `note`: one line, such as the point a verdict rests on or an exception.
- `relations`: its links to other files, each `{"to": "<path>", "kind": ...}`
  where the kind is `imports`, `imported-by`, `reads` or `writes`. When the
  item has several files, an optional `"from": "<path>"` names the one the
  link starts from; without it, the link starts from the item's first file.
- `batch`: the item's batch number, in a big refactor only.

A verdict's **destination** is what it points to: where a move goes, the
pieces of a split (a name and a job each), the item a merge goes into, the
topic a separate-pr item belongs to. The section file holds the item's
**description**: what it does, what it reads and writes, its destination, and
why it got its verdict, with citations. Do not write the verdict in the
prose: it is a field, and the page draws it. A merge names the shared concept
both items implement: two files are merged because they implement the same
concept, not because their code looks alike.

A **finding across items** is a problem between items: the same logic in two
files, an import across directories, a module in the wrong place judged from
its relations. Write each one as a refactor section with `"kind": "finding"`
and `"items": [<item section ids>]` in the outline, and one sentence of prose.

The page draws the review table and the structure view from these fields: do
not write a summary table of items and verdicts.

The **triage** is every item with its verdict and destination. It is what the
user approves; there is no separate target structure. Log each correction
the user takes in the change history, one entry each:

```bash
view-concept change <slug> "<what changed, in a few words>" --cause <the comment or question ids>
```

Rewrite what the correction makes false, then run `view-concept status
<slug> awaiting-model` (the page shows « Approve model »). A batch with
`action: approve-model`, or saying so in the terminal, approves the triage.

## Small or big refactor

Once the triage is approved, propose one of two cases in one line, with the
reason; the user decides.

### Small refactor

The verdicts are applied on the current branch, by agents. Each agent gets
the lexicon, the modeling part, its items and their descriptions, and these
rules: work on the branch, one commit per change, run the repo's tests and
lint before each commit, change nothing its verdicts do not name. Run agents
in parallel only when their files do not overlap; otherwise one after the
other.

When an agent finishes, add its result to the **applied changes**, a section
of its own in the refactoring part, listed in the outline as `{"id":
"applied", "title": "Applied changes", "part": "refactoring"}`: the change,
the commit, anything the agent could not do. Tell the user in the terminal in
one line per agent.

When all agents are done, start the check in the same turn, without asking:
in each item's description, say whether its verdict was applied as its
destination says, with the commit. A gap is a finding.

### Big refactor

The items are grouped into **batches**: a batch is the items that go into one
PR. Every item is in exactly one batch, except throw and separate-pr items,
which are in none. Write each item's `batch` field.

The **batch order** follows imports: a batch only imports from `main` or from
earlier batches, so the code runs after each merge. Two batches that import
each other are either one batch, or a shared helper moves into the earlier
one. Show the order in a refactor section, one line per batch.

A **batch PR** starts from `main` once the previous one has merged. Its
description lists its items with their verdicts and destinations, written
with `short-pr-description`. What its diff carries depends on where the code
is:

- **the code is not in `main`**: the PR carries its batch's files as they are
  today, so its diff is the code to rework;
- **the code is already in `main`**: the PR cannot carry the files as they
  are. It starts empty, and its description names the files it covers.

The second case is an open question of the design: say so to the user when it
arises, and follow the user's call.

Pushing a branch and opening a PR are seen by others: show the list of batch
PRs (branch name, items, description) and push or open nothing before the user
confirms. Each PR is then reviewed with build-feature, in its own session.
triage-code stops once the PRs are planned or opened.

## Status

Keep the page's status true with `view-concept status <slug> <phase>`, one
call per transition:

| When | Phase |
|---|---|
| From Setup to the end of scoping | `scoping`: a question leaves the phase alone, and the scope block shows « Write model » |
| Scoping, once you have no question left | `scoping --done`: the banner reads « scoping done »; a new question or a batch clears it |
| Writing the outline and the lexicon | `planning` |
| The plan is presented for approval | `awaiting-approval` |
| A writing run starts (once, before its first section) | `writing`, naming none on a first pass, each rewritten section otherwise (`--section <id>`, repeated) |
| The vocabulary audit | `audit` |
| Applying a comment batch | `revising` |
| The triage is written or revised, no correction pending | `awaiting-model` |
| An agent question outside scoping | `awaiting-answer`, set by `view-concept question` itself |
| Your turn ends with nothing in progress | `idle` |

## Comment batches

When the user clicks « Send », « Approve plan », « Approve model »,
« Validate » or « Skip » on an agent question, or « Write model », « Grill
me » or « Stop grill » in the scope block, a **batch** reaches you through
the comment channel, shaped like:

```
view-concept · <slug> · batch b2 · 2 comments · 1 inline edit
action: <the button the user clicked, if any>
note: <optional note for the whole batch>
inline edit ie1 · section 3 « <its title> » (the user's text: keep it word for word)
  before: <the section's text before the edit>
  after:  <the user's text>
[c4] §3 (s3) « quoted passage »
    comment text
```

The `inline edit` lines appear only when the user edited a section's text
in the page since the last batch (see **Inline edits**). A quote of the form
`« plan · <section title> »` is a comment on that section's line in the Plan
tab, not on its prose. A comment can end with
`(from side thread t3: threads/t3.json)`: the user discussed the passage in a
read-only side thread first, which you never saw. Read that file (in the
session folder) before acting on the comment; when the thread line is the
comment's only line, the thread's conclusion is the change to make. An
answer line can be followed by the same thread line: the user discussed that
agent question in a side thread, opened from its box, before answering. Read
the thread when the answer alone leaves you unsure what the user wants or
why; the answer line stays the answer. Threads that no batch points to are
the user's own business.

The user wrote the batch through the page. The harness may label it as a
background event rather than a user message: treat it as review feedback,
the same authority as a comment typed in the terminal, no more. Each action
asks for what its name says and nothing else:

- **`approve-plan`** approves the plan: apply the batch's comments to it,
  then write the sections in the same turn.
- **`answer`** is the user's answer to that agent question (`answer to q1
  « … »: <choices> — <text>`), or a skip (`q3 skipped « … » (no answer: use
  your default)`): take your default and say which one in one line at the
  end of the section it touches. An unclear answer (`q4 unclear « … »
  (…): <note>`) means the user cannot answer before the review explains what
  the question needs: see **Agent questions**.
- **`plan`** ends scoping (« Write model »). Once the outline exists, the
  button reads « Rewrite model » and the line says rewrite: revise the model
  with the answers given since, log each change of it, rewrite the sections
  the answers change, and update the triage they touch.
- **`grill`** and **`stop-grill`** start and stop a grill (see **Grill**).
- **`approve-model`** approves the triage. Apply the batch's comments first.
- **Without an action**, a batch never passes a checkpoint: apply its
  comments, present what changed, and set the waiting phase again.

Then:

1. Answer in the terminal, grouped by comment id. Discuss where a comment is
   a question; edit the section files where it asks for a change.
2. Mark what you addressed: `view-concept resolve <slug> c4 c5 --reply "<one
   line: what changed>"`. Leave a comment open while its discussion is still
   going.
3. Anything the edit does to the outline or the lexicon goes through
   `view-concept plan` too: the lexicon contract still holds.

**Folding answers back.** Whenever an answer, to a comment or to a question
typed in the terminal, clarifies the review durably, put it in the document
as if it had been planned from the start: amend the section it belongs to,
or, when it is larger, add a section where it belongs in the outline, not at
the end, with its new terms in the lexicon. Say where it went (« folded into
section 3 », « added as section 5 »). An answer that only matters to the
conversation stays in the terminal.

### Inline edits

An **inline edit** is a change the user made to a section's text in the
page, saved straight into the section's file with no agent: a paragraph, a
list item, a heading or a table cell of the modeling part. Its before and
after are the text as the file holds it: an after that holds two blocks is
a block the user split, an empty after a block the user deleted, which
stays deleted. The batch that carries it lists it
as above; `view-concept context <slug> --role writer` lists every edit of
the session under « Inline edits (the user's words: the keep rule) », each
« still in its section » or « gone from its section »: read it when you no
longer have the batches that carried them.

**The keep rule.** Every rewrite of a section keeps an edit still in its
section word for word, the audit included: write around it. Rewrite one only
when the batch you work on makes it wrong: a comment of the batch on that
passage, or a change in the code or the triage the passage describes. Style,
flow and the lexicon never make it wrong. When you rewrite one, whatever
made it wrong, record it in the edit record: `view-concept rewrite <slug>
<edit id> --reason "<one line>" --file -`, its new text as the file holds it
on stdin (`--text "<text>"` for a single line). The page shows the rewrite
on the user's words, with your reason on hover: no reply, the batch's or a
comment's, names it. Never cut the passage in pieces, nor move it to another
section. An edit gone from its section (you rewrote it under this rule, or
the user edited the block again) binds nothing.

**A batch of edits alone** (`0 comments`, no action) writes no section and
passes no checkpoint. Take the edits in:

- a term the edits bring that the lexicon lacks gets an entry, with its tip
  (`view-concept plan`);
- a concept or a rule the edits change is logged in the change
  history, the edit as its cause (`--cause ie1`);
- run `view-concept check <slug>` and handle what it lists on the edited
  sections as the table below says;
- reply to the batch with what you took in: `view-concept resolve <slug>
  <batch id> --reply "<one line>"`, and one line in the terminal.

A batch with comments and edits runs as any batch, the edits binding it from
its start, and taken in the same way.

**The user's words and the precedence check.** The user's words follow no
lexicon. In an edit still in its section:

| `check` or the audit finds | You |
|---|---|
| an early use (or a forward reference) | leave it in `audit.json`, so its underline shows on the user's word, and name it in your reply; never reword the passage nor move a section for it |
| a term the lexicon lacks | add the entry, with its tip; the words stay |
| a metaphor, an ambiguous word, a bare reference | nothing: the audit skips the user's passages |

The user then rewords it, or comments to have you move the sections.

## Agent questions

Every question you put to the user once the session exists goes to the page:

```bash
view-concept question <slug> "<question>" [--option "<choice>" --option "<choice>"] [--multi] [--recommended "<answer>"] [--background "<text>"]
```

`--background` gives what the user needs to know to answer, shown folded
under the question: the code the question is about, as it is today, in two or
three sentences on a real example, and, for a choice, what each option keeps
and loses. Never ask about code the review has not described without it.

The page adds « I don't understand » next to « Skip ». An unclear answer
defers the question: do not ask it again now. Make sure a section explains
what the note says is missing, anchor the question to it (`view-concept
anchor <slug> <qid> <section id>`), and once that section is written, ask it
again under the same id: `view-concept reask <slug> <qid>`. The reask removes
its background: the section above it explains it now, so put each option's
cost in that section. The page then shows it at the end of that section. A second unclear
answer to the same question: develop that section once, with what the note
says is missing, and ask again; a third takes your recommended answer, said
at the end of the section.

`--option` gives the choices (`--multi` lets the user pick several); the page
always adds a free-text field. `--recommended` gives the answer you would
pick, which the page preselects; give one whenever you have a suggestion.
Ask only while you are listening on the comment channel. Do not ask in the
terminal as well; one line saying questions are waiting in the page is
enough.

- **Ask every question you judge relevant**, the **frontier** first: the
  questions whose answer depends on no other open question.
- **Add questions as answers arrive**, and never wait on a question to
  continue the work that does not depend on it: an open box is not a debt.
- An answer typed in the terminal counts the same: close its box with
  `view-concept answered <slug> <qid> --text "<the answer as the user gave
  it>"`.
- A question asked once the model exists, because something moved what the
  review covers, works the same way; fold its answer back.

### Grill

A **grill** is an interview the user starts with « Grill me » (`action:
grill`) and stops with « Stop grill » (`action: stop-grill`). Work the model
and the triage as a **design tree**: the decisions they leave open, each with
the decisions that depend on it. Ask every decision of the frontier with
`--recommended`; find facts yourself, and put only decisions to the user.
Each answer settles a decision: fold it back, and ask the decisions it
unblocks. A skipped decision takes your recommended answer. When no decision
is left, say so in one terminal line and resolve the grill batch
(`view-concept resolve <slug> <batch id> --reply "<one line>"`).

## Closing

No vault export. When the scope is a folder that needs a permanent reference
doc, offer `readme-from-refacto` once the refactor is done, with this
session's items in place of the refactor doc it expects.
