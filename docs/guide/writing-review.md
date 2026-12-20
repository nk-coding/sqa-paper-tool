# Comments, suggestions and the review margin

Select text in the editor and a small menu appears above the selection: *Comment*,
*Link claim…* ([claims](./writing-claims)), *Suggest edit* and *Needs evidence*
([verifying claims](./verifying-claims#passages-that-need-evidence)), as far as your role allows.
Commenters may comment and mark passages as needing evidence; editors may do all four. Guests of a
share link do not mark passages.

The same are offered on a text selection in the **compiled PDF**. The comment is still
placed in the source: the selected words are looked up in the LaTeX around the place the build
records for them (the build's positions, else SyncTeX). Citations, references and inline math
between those words are part of the passage, and a group the selection cuts is closed
(`\emph{multi-agent}`, not `\emph{multi`). The file then opens beside the PDF, and the new card
opens at that passage; in the *PDF* layout with the review margin on, the card opens in the margin
beside the PDF instead, level with the selection, and the layout stays. While you write, the passage is marked in the PDF. A selection the source does
not spell out, such as a formula, a citation label or a page header, gives a notice instead.

## The review margin

Comments, claims and suggestions live in the **review margin**, a column right of the editor
(as in Overleaf). The speech-bubble button in the editor toolbar, next to *Source / Both / PDF*,
shows and hides it in every layout; its pill counts what the margin shows (amber while something
waits: open comments, pending suggestions). Whether the margin is open is remembered per project.
Drag its left edge to make it wider or narrower (arrow keys when the edge has the focus, double-click
for the initial width); the width is remembered and holds for the PDF layout's margin too.

In the **PDF** layout the margin sits right of the PDF instead and holds the whole document: one
card for every comment, claim and suggestion of every file the PDF is built from, level with where
its passage is typed, scrolling and zooming with the PDF. Cards work as beside the editor (replies,
resolving, review); focusing one marks its passage in the PDF without opening the source. Items the
PDF does not show (a file the build does not typeset, a passage it leaves out, orphaned ones, or one
added after the last build where no SyncTeX data places it) are listed under *Not in the PDF* at the
top, with their file; clicking one opens its file beside the PDF. While this margin is open, every
card's passage is marked faintly in the PDF, tinted like its card (comments amber, claims blue,
suggestions green): pointing at one marks its card, clicking it focuses the card (dragging over it
still selects text). A comment, claim or suggestion on a PDF selection is written right there: its
card opens in this margin at the selection, the source file is opened behind the PDF.

The margin shows the open file only. Every comment thread, claim and pending suggestion is a
card level with the line it belongs to and scrolls with the text; scrolling over the margin
scrolls the editor. When cards would overlap they stack downward, and a thin line joins each
moved card to its line.

- **Focus**: a plain click in highlighted text only places the cursor, so you can edit there
  without anything opening. To open an item, Ctrl+click (Cmd+click on a Mac) its highlight, click
  its dot in the gutter, or use *Show in review margin* in its hover card. While the margin is open, the card of
  the item the cursor is in gets a ring, but it does not expand and nothing moves. Click
  a card and its passage is highlighted. The focused card shows everything (full texts, the
  reply box, evidence, the reason of a suggestion) and sits exactly on its line; the other
  cards make room. Click the empty margin to unfocus.
- **Hover**: with the margin hidden, the highlights stay in the text; rest the mouse on a
  comment or a suggestion to read it in a small card: author, date and text (the first comment
  and the latest replies), or for a suggestion what it would change and why. Its links show it in
  the margin, resolve the comment or accept / reject the suggestion (as far as your role allows).
  Claims have their own hover (review state and evidence). With the margin open there is no card;
  hovering a highlight marks its card in the margin instead.
- **In the PDF**: the focused comment, claim or suggestion is also marked in the compiled PDF,
  over the words of its passage like a text selection, and the PDF scrolls there if the passage
  is off-screen (not while you are scrolling the PDF yourself), also for items of files that are not
  open. Unfocusing clears the mark; in the *Source* layout, or without a build that has SyncTeX
  data, nothing is marked.
- **Previous / next**: the arrows in the margin's header (or Alt+F9 / Shift+Alt+F9 in the editor,
  also in its context menu) step through the items the filter shows, in the order of the text,
  and wrap at the ends; *n/total* says where you are. Orphaned items are skipped.
- **Filters** at the top: *All*, comments, claims, suggestions (with their numbers in this
  file). Each kind switches on and off on its own; a project starts with comments and suggestions,
  so claims and their evidence show once you switch them on (or open a claim, or pick a validation
  group). The choice holds while you stay in the project. Resolved comments are hidden; the eye
  button shows them.
- **New items**: *Comment*, *Link claim…*, *Suggest edit* and *Needs evidence* in the selection menu
  open a new card at the selection's line, with the cursor in it (Esc cancels). A needs-evidence mark
  takes an optional note and then shows in the Claims area, not in the margin.
- **Orphaned** items of the file — their text is gone — are pinned at the top as
  *Orphaned (n)* with their original quote and *Re-attach* (see
  [Orphaned claims](./writing-claims#orphaned-claims)).

The margin is beside the source editor, or beside the PDF in the *PDF* layout; never beside images
(an item made on the PDF opens its source file).

## Comments

*Comment* opens a new thread on the selected passage (Ctrl+Enter saves). The passage is
highlighted in the editor. Every card shows its replies under the first comment; *Hide replies*
folds them away for this session (*Show n replies* brings them back). Clicking a card puts the
cursor into its reply box (a highlight Ctrl+clicked in the text leaves it in the editor). Write a
reply and press Enter or the send button (Shift+Enter starts a new line); the box grows with
your text. The check mark at the top right of the card resolves the thread (on a card that is
not focused it shows on hover); the reopen arrow in the same place brings a resolved one back.
You can edit and delete your own comments; the owner may delete any. Type `@` to mention a member: they are
[notified](./notifications#mentions), and the mention shows as a pill with their name.

Comments stay attached to their passage while the text changes around it. When the passage is
gone they move to *Orphaned* with the quote they were made on (see
[Orphaned claims](./writing-claims#orphaned-claims) for when that happens). Orphaned threads and
threads at an *approximate position* (dashed underline) can be re-attached to a passage you
select, or confirmed in place, as described there; commenters may do that for threads.

A comment never forgets what it was written about. Once its passage reads differently, the focused
card shows *Original text* with the words it was first made on: changed words are marked against
today's text, a passage that moved to another file names that file, an orphan shows its original
words. The history button next to it opens the *Original version*: the whole file as the git snapshot
of that moment had it, highlighted like the editor, with the passage marked and scrolled into view.
Claims show the same.

## Suggestions

A suggestion is an edit that does not touch the text until someone accepts it. They come from
two places:

- **You**: select text, *Suggest edit*, write the replacement and optionally why.
- **The project agent** in the project's [chat](./chat), which can only suggest, never edit.

In the text a suggestion shows as a tracked change: the old words struck through, the new ones
next to them, in the colour of its author. Typing with [track changes](#track-changes) on makes
suggestions too. Its card shows the word-level diff (only the changed words with a little context
around them; long unchanged text is cut to "…") and who proposed it. Editors *Accept* or
*Reject* it on the card or right in the text; the focused card also offers *Accept all* for the
whole group (for example everything one chat answer proposed), which applies them in order and
stops at the first one that no longer fits.

A suggestion is applied only if the text it was made against is still exactly there. If someone
changed that passage in the meantime, accepting marks the suggestion **stale** instead of
applying it; ask the agent again or edit by hand. A pending suggestion whose passage moved or
vanished shows *Re-attach* (and *Confirm position* at an approximate position): after
re-attaching, it replaces the text of the passage you selected, and accepting expects exactly
that text (editors).

The project agent's reason for a suggestion may quote papers, so share-link guests and agent
tokens see its suggestions without the reason; reasons people write themselves stay visible to
everyone.

## Track changes

With **Track changes** on (the pen button in the editor toolbar, *Tracking* while it is on), what
you type does not change the text for anybody. It becomes your own suggestion, a **tracked change**:
inserted text appears in your colour where you typed it, deleted text stays in place struck through.
Keep typing at the same place and it stays one change; Backspace takes your own inserted text back
first; *Undo* (Ctrl/Cmd+Z) steps back through your tracked typing. A change that ends up changing
nothing disappears by itself. Others see your changes appear as you type; the compiled PDF, the git
history and downloads contain only accepted text.

- **Who tracks**: editors switch it on or off for themselves (remembered per project in this
  browser). *Track changes for everyone* in Project settings → Manuscript locks it on for all
  members. Commenters always type tracked changes — that is how they can propose wording. Share-link
  guests cannot track changes; when everyone tracks, a guest's editor is read-only.
- **Reviewing**: tracked changes are suggestions with a pen icon on their card. Editors accept or
  reject one on its card, in its hover card or with the buttons next to the focused change, and all
  at once with the *Accept or reject all* menu at the top of the review margin: everything in this
  file, everything of one author in this file, or everything in the project. Changes whose passage
  someone else changed meanwhile turn stale and are skipped.
- Your own inserted text is edited from its end (typing, Backspace, Undo); to rewrite it in the
  middle, reject it or let an editor do so and type again.

## The project agent

The project's [chat](./chat) (Chat in the project rail) works over the project's papers and its
files. On top of the paper tools the agent can

- list, read and search the project's files,
- read the diagnostics of the latest build and compile,
- list claims and attach evidence to them,
- propose edits, which arrive as suggestions in the review margin.

Ask it to write text for the paper ("write a paragraph about X", "extend the related work") and
it proposes that text in the manuscript as a suggestion: at your selection or cursor if you sent
the message from the dock beside the editor, otherwise in the section where it fits; it asks only
when it finds no sensible place. Its answer says what it proposed and where. Text in the chat
itself you get by asking for it there; a report goes to *Reports*.

Like every chat answer, its statements cite their sources. The chat is available to signed-in
members only, not to guests of share links.

External agents with a token are different: with `projects:write` they edit files directly, and
every edit is attributed to the token and ends up in the git history. See [MCP and REST](../agents/mcp#writing-projects);
the tools of both agents are described in [Writing: references and agents](../develop/writing-agents).
