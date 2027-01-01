# Comments, suggestions and the Review panel

Select text in the editor and a small menu appears above the selection: *Comment*,
*Link claim…* ([claims](./writing-claims)), *Suggest edit* and *Needs evidence*
([verifying claims](./verifying-claims#passages-that-need-evidence)), as far as your role allows.
Commenters may comment and mark passages as needing evidence; editors may do all four. Guests of a
share link do not mark passages.

The same are offered on a text selection in the **compiled PDF**. The comment is still
placed in the source: the selected words are looked up in the LaTeX around the place the build
records for them (the build's positions, else SyncTeX). Citations, references and inline math
between those words are part of the passage, and a group the selection cuts is closed
(`\emph{multi-agent}`, not `\emph{multi`). The source file opens in the background (the layout
stays), and the new item's form opens as it does in the editor (below). While you write, the passage is marked in
the PDF. A selection the source does not spell out, such as a formula, a citation label or a page
header, gives a notice instead.

## The Review panel

Comments, claims and suggestions are listed in the **Review panel**, a side panel of the project
rail on the left (the speech-bubble icon right below *Search*), as in Overleaf. It opens where the
file tree is, so the editor and the PDF keep their full width; click the icon again (or the panel's
collapse button) to close it. Its badge counts what waits for someone: open comments, pending
suggestions and claims whose review needs work (rejected, changed since the review, text deleted, or
the checker disagrees). Nothing opens the panel by itself; opening an item does (see *Focus*).

- **This file or Document**: the switch in the panel's header shows the items of the active tab's
  file, or lists the whole document. The choice is remembered per project; a project starts with
  *This file*.
- **This file: cards beside their lines**: each item is a card level with its line in the editor, as
  in a margin, only on the left. The cards scroll with the editor (scrolling over them scrolls the
  editor too); where items are close together, the cards stack downward with a thin line to their
  place. Click a card to open it: it expands where it is, and the others make room.
- **The PDF layout: cards beside the PDF**: with only the PDF shown, the cards of the whole document
  sit level with their passages in the PDF and follow its zoom and scrolling. Items the PDF does not
  show are listed at the top (*Not in the PDF*). With the PDF in its own window, the panel lists the
  document as rows instead.
- **Document: rows by file**: one group per file in the order the PDF typesets them (files the build
  does not typeset come after them). The active file's group opens and comes into view when you switch
  tabs; click a group's header to fold it.
- **Rows**: each item is one row in the order of the text: its kind, author or review state, when,
  the quoted passage and the first words of the comment or the suggested text. Pointing at a row
  shows its quick actions at the row's end: resolve a comment, accept or reject a suggestion (as far
  as your role allows). Arrow keys move between rows, Enter opens one.
- **Open a row**: click it and it expands into the full item (replies and the reply box, evidence
  and the checker, the reason of a suggestion and accept / reject); only one row is open at a time.
  Its passage is shown: in *Source* and *Both* its file opens at the passage, selected, while the
  keyboard stays in the list; in the *PDF* layout the PDF scrolls to it. Click the open row again,
  press Esc on it, or click the empty list to fold it.
- **Focus from the text**: a plain click in highlighted text only places the cursor, so you can
  edit there without anything opening. To open an item, Ctrl+click (Cmd+click on a Mac) its
  highlight, click its dot in the gutter, or use *Show in the Review panel* in its hover card: the
  side panel switches to Review and the item's card or row opens and comes into view (with *This
  file*, an item of another file, such as one clicked in the PDF, opens that file). While the panel is
  open, the item the cursor is in is marked, but it does not open and nothing moves.
- **Hover**: with the panel closed, rest the mouse on a comment or a suggestion to read it in a small
  card: author, date and text (the first comment and the latest replies), or for a suggestion what it
  would change and why. Its links show it in the panel, resolve the comment or accept / reject the
  suggestion (as far as your role allows). Claims have their own hover (review state and evidence).
  With the panel open there is no card; hovering a highlight marks its row instead.
- **In the PDF**: the opened comment, claim or suggestion is also marked in the compiled PDF, over
  the words of its passage like a text selection, and the PDF scrolls there if the passage is
  off-screen (not while you are scrolling the PDF yourself), also for items of files that are not
  open. Folding the row clears the mark; in the *Source* layout, or without a build that has SyncTeX
  data, nothing is marked. While the panel is open, every listed item's passage is also marked
  faintly in the PDF, tinted by kind (comments amber, claims blue, suggestions green): pointing at
  one marks its row, clicking it opens the row (dragging over it still selects text).
- **Previous / next**: the arrows under the panel's header step through the listed rows in reading
  order and wrap at the ends; *n/total* says where you are. Alt+F9 / Shift+Alt+F9 in the editor (also
  in its context menu) step through the items of the open file. Orphaned items are skipped.
- **Filters** under the header: *All*, comments, claims, suggestions (with their numbers in the
  listed scope). Each kind switches on and off on its own; a project starts with comments and
  suggestions, so claims and their evidence show once you switch them on (or open a claim, or pick a
  validation group). The choice holds while you stay in the project. Resolved comments are hidden;
  the eye button shows them.
- **New items**: *Comment* and *Suggest edit* in the selection menu open a small form right at the
  selection, with the cursor in it; the side panel stays as it was (the file tree, for example).
  Ctrl+Enter saves, Esc cancels and puts the cursor back in the text. *Link claim…* and *Needs
  evidence* open the side panel on Review with the form at the top, because they pick evidence and
  groups there. In the PDF window, every new item's form opens in the Review panel. A needs-evidence mark takes an optional note and then shows in the Claims area, not in
  the panel.
- **Pinned**: items whose text is gone are pinned at the top as *Orphaned (n)*; open one for its
  original quote and *Re-attach* (see [Orphaned claims](./writing-claims#orphaned-claims)). In the
  *PDF* layout, items the PDF does not show (a file the build does not typeset, a passage it leaves
  out, or one added after the last build where no SyncTeX data places it) are pinned there too, as
  *Not in the PDF (n)*; opening one opens its file beside the PDF, and an open row offers *Show in
  source*.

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

## Preview the PDF with all suggestions

While suggestions or tracked changes are pending, the bar above the PDF has a switch: **Current** and
**With suggestions**. The second shows the PDF as it would look if every pending suggestion were
accepted. Nothing is accepted by looking: the text stays as it is for everybody.

- The line below the bar says how many suggestions are applied and how many are *left out*, because
  their text changed since or an older suggestion changes the same passage. Click the number for the list.
- Changed passages are tinted green; a thin red bar stands where text was deleted. Point at a mark to
  read the suggestion, click it to open its card with *Accept* and *Reject*. *Mark the changes* switches
  the marks off for a clean read.
- The preview follows along: accept, reject or add a suggestion and it is made again.
- If the suggestions break the document, the line shows the LaTeX error and leads to the suggestion at
  that place, before anybody accepts it.

Only members of the project see the preview, not guests of a share link. It is not available in the
separate PDF window or on the phone.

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
  at once with the *Accept or reject all* menu in the Review panel (under its header with *This file*,
  in each file's group header with *Document*): everything in this file, everything of one author
  in this file, or everything in the project. Changes whose passage someone else changed meanwhile
  turn stale and are skipped.
- Your own inserted text is edited from its end (typing, Backspace, Undo); to rewrite it in the
  middle, reject it or let an editor do so and type again.

## The project agent

The project's [chat](./chat) (Chat in the project rail) works over the project's papers and its
files. On top of the paper tools the agent can

- list, read and search the project's files,
- read the diagnostics of the latest build and compile,
- list claims and attach evidence to them,
- propose edits, which arrive as suggestions in the Review panel.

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
