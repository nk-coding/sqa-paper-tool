# Verifying claims

When an agent (or a co-author) writes related work, every sentence about the literature should be
linked to the passage that supports it, and a person should have checked each link. The tool keeps
track of that: per **claim** (one sentence ↔ its evidence) it records whether a person verified it,
rejected it, or has not looked yet — shared by everyone in the project.

This page is about claims in the manuscript. For the citations of the chat's own answers see
[Verifying citations](./verifying-citations); for creating claims by hand see [Claims](./writing-claims).

## Where links come from

- **External agents** link while they write: they find evidence with the capped search tools and
  attach it to the sentence (`link_evidence`, `cite_item`; [agent guide](../agents/mcp#linking-evidence-while-writing)).
  They are told to link every sentence that states something about the literature, cited or not,
  and to anchor the claim on what its evidence supports: where a citation backs one term or clause of
  a sentence about your own work, that clause with its cite.
- **The project chat** names the evidence for each sentence of an edit it proposes; when you accept
  the suggestion, the sentences become claims with that evidence.
- **People** link claims in the editor (*Link claim…*) or by dragging an item from the reader into
  the text.

A claim cites what its passage cites. When the passage has no `\cite` of its own but its sentence
does, typically one that ends in `~\cite{key}.` and was selected without it, the claim takes the
sentence's keys and is a citation claim, as the claim form proposes. Only a claim made as *free* stays
free.

## The checker

A few seconds after a link is made or changed, an internal model (the **checker**) reads the
sentence and the linked passages and judges the link. It also reads what a reader has in front of
them — the section heading and the sentence or two before the claim in its paragraph — so a sentence
that starts with "It …" is understood; that context only helps reading, the checker judges the
claim itself. A citation supports the words it is attached to, not the whole sentence: in "…, we
apply chaos engineering [10]: it injects production faults into a running system and checks an
invariant, here convergence." the checker judges chaos engineering and what it is, not that you apply
it to your tool or that your invariant is convergence. Under the rationale it shows the part it
checked (*Checked: "…"*):

| Verdict | Meaning |
|---|---|
| supports | the passages say what the sentence says (numbers included) |
| partly supports | some of it is there, some is missing or weaker |
| does not support | the passages do not say this, or contradict it |
| cannot judge | no evidence, or evidence without text |

It names the **decisive** passage (starred) and gives a short rationale. When a link does not hold
and the sentence cites papers of the project, the checker looks for a better passage in them and
links it itself (shown as *linked by the checker*). It never removes evidence and never changes a
link a person has verified.

**Proposed evidence.** When a link *partly supports* the sentence and no single passage of the cited
papers supports all of it, the checker looks for a passage that covers the missing part. If that
passage and the linked evidence together support the sentence, the claim card shows *The checker
proposes this evidence*, with the passage, its page and the reason; a click on the passage opens it
in the reader. *Add as evidence* links it like any evidence (the claim is then checked again);
*Dismiss* drops it, and the checker never proposes or links that passage for this claim again. The
checker never adds a proposal by itself. Agents see the proposal too and take or dismiss it the same
way; share-link guests do not see it. *Check again now* (the robot) in the Claims area and on a claim card in
the editor runs it again on demand: *Checking…* while it runs, then the new verdict, or why the
check failed.

When you edit the sentence of a claim — or the sentence or two before it that the checker reads as
context — to answer the checker, the claim is checked again by itself a few seconds after you stop
typing; meanwhile its verdict reads *re-checking…* and the old rationale is marked *Before the
change*. Claims whose text did not change are not judged again.

When a claim cites data (a CSV, JSON or log source) and its sentence states numbers, a fixed
**number check** compares them with the cited values (rounding and `70.2%` = `0.702` allowed).
Below the rationale it lists the numbers *not in the cited data* (in red) and those *found*; a
missing number holds the verdict at *partly supports* at best.

## Passages that need evidence

To flag a statement nobody has backed yet, select it in the editor and pick **Needs evidence** in the
selection menu; add a note if you like (why, or what source is missing). Agents mark passages the same
way. Nothing is marked automatically. A marked passage is listed in the Claims area (amber, review state
*Without evidence*) with its note and who marked it, until claims with evidence cover it — together at
least half of it, and every `\cite` in it inside one of them. If it needs no evidence after all (it
describes your own work, say), **Remove mark** (D) in the Claims area; agents may remove marks too. Removing a
mark never changes the text.

## The Claims area

**Claims** in the project rail (the list-with-checkmarks icon) holds everything about the project's
claims. It opens the queue: every claim and every passage marked as needing evidence in reading order
(the main file from the top, `\input` files where they are included). Links to the old address
`…/verify` lead here, and so does the Literature overview's former *Claims* tab (`…/related?tab=claims`).

- **Left**: the queue under one column of filters, read top-down: the group bar (below), the
  **review state** (a select, each choice with its count) — *To verify* (unverified, changed or text
  deleted), *Unverified*, *Changed*, *Text deleted*, *Rejected*, *Verified*, *Without evidence* (no
  evidence, plus the passages marked as needing evidence), *All* —, then the **checker** (*Checker
  disagrees*: partly or not supported; or one status: unchecked, supported, partial, unsupported,
  contradicted, error; each with its count) and the **file**. A wide queue column (480 px and more)
  puts the review state beside the group switch, in one row, each select over the one below it. Whatever narrows the list beyond the
  review state (the group, the checker, the file) shows as a chip under the selects; a click on a chip
  removes it, *Reset* removes them all. The review state's counts follow the narrowing. The top bar
  keeps only the title, *Citations without claim* (a toggle with its count, as it lists no claims) and
  the progress (*12 of 40 verified*). A link from before (`?filter=disagrees`) opens *All* with
  *Checker disagrees*.
- **Middle**: the sentence in its source, a few lines around it with the sentence marked, file and
  line; the checker's verdict and rationale; the review so far (who, when, note). The switch
  *Source | PDF* in the pane's header shows the sentence in the compiled manuscript instead and
  follows the queue as you walk it; the choice is remembered in this browser.
  The PDF takes the pane's whole free height; the claim's details (for a passage marked as needing evidence,
  its note and who marked it) sit in a strip below it (at most two fifths of the pane, scrolling on its own), so the PDF
  stays in place as you step through the queue.
  When the PDF cannot show the sentence (no build yet, or its file is not part of the PDF), the
  source is shown with a note saying why.
  Select words in that PDF to **comment** on them or mark them as **needing evidence** (editors may
  also *Link claim* or *Suggest edit*),
  as in the editor's PDF: the form opens right under the sentence, so you stay on the claim; the
  comment is anchored on the LaTeX source of the words and shows in the editor's Review panel.
  **Mark all claims**, the switch above the PDF (on by default, remembered in this browser), is for
  seeing **where claims are missing**: every sentence the queue lists is marked in the colour of its state, as its pill in the queue (verified green,
  unverified grey, changed blue, rejected red, checker disagrees amber; a passage marked as needing
  evidence amber with a dashed underline), the current one ringed (its underline gives way to the ring). Text without a claim stays plain. Switch it off
  to see only the current sentence marked. The line above the page names each
  colour (point at its icon) with its count, and how many listed items this PDF does not show
  (written after the build, text deleted, or in a file it does not typeset). Click a mark to select
  its claim, as in the queue; pointing at one highlights its row. The filter decides what is marked:
  *All* shows every claim, *To verify* only the work left. Select words without a claim to link one
  right there (*Link claim*).
  Below the sentence: the claim's group and cite keys, *Checking…* or why the last check failed, an
  **approximate position** (the text moved; editors *Confirm position* or *Re-attach*), the words the
  claim was **first written about** once they read differently (with the git snapshot of that moment),
  and the evidence *Suggest evidence* found.
  The PDF ends in its column on a band of the grey desk, so a page cut off at the bottom reads as cut
  off by the window.
- **Right**: the evidence — paper, item, page, who linked it — and the PDF page of the selected
  item with the passage highlighted. Editors remove an item with the bin on its row. A [source](./sources) span shows in its viewer instead, the span
  marked; one a newer version changed shows as a diff. Evidence marked *lost* cites a sentence that a
  new analysis of the paper's PDF no longer has (an administrator re-analysed it, for example to
  recover its references): it keeps the text it cited, its claim shows *changed*, and it needs to be
  linked again to the sentence as it is now. Evidence whose sentence was found again moves along by
  itself and keeps its verification.

**The paper's citation in your PDF.** Each paper in the evidence starts with the short citation your
compiled PDF uses for it, such as `[10]` or `Smith et al., 2020`, so you can match it with the page. The
same label stands in the Literature list and on the claim's cite keys. *not cited* means that the PDF does
not cite this paper. The label follows each new build.

**Citations in evidence.** An evidence sentence that itself cites other work ("as [34] showed") shows
its markers as small blue pills, in the evidence list and on the claim's card in the Review panel;
the evidence's PDF shows them too. Point at a pill (tap on a phone) for the reference card: which work
it means, *Open* it when it is in the project, or *Add to Literature*
([Literature](./related-work#reader)). Worth a look: the sentence may only be reporting what the
cited work found. The checker says so too: under its reason, "This evidence cites [34] Smith et al.,
2020", with the same card on the marker. That is a hint for you; the checker's verdict does not
count it.

Added from a claim's evidence, the work is searched for the passages that back the citing sentence,
and they are **proposed to the claim**: listed on its card under *Found in the cited work*, each with
its place, text, the checker's reason and the sentence that cited it. Commenters and up add one as
evidence or dismiss it (it is not proposed again); a row opens the passage in the reader. A work with
no PDF yet is searched once its PDF is analysed, and you get a notification then.

Keys (not while typing in a field):

| Key | Action |
|---|---|
| V | verify the link, go to the next |
| R | reject: type a note (what is wrong, what should change), Ctrl+Enter |
| S or → | skip to the next |
| ← | back |
| E | open the sentence in the editor: selected there, its row open in the Review panel, marked in the PDF |
| A | add evidence: search the project's papers and pick an item, or (tab *Sources*) select a span of a source |
| D | (passage marked as needing evidence) remove the mark: it needs no evidence |
| G | move the claim (or the selected claims) to a validation group |

The action bar under the sentence has the same actions as buttons, and *Mark unverified* for a claim
someone verified or rejected. Editors also **Suggest evidence** (candidates from the cited papers,
each with its score: *Add as evidence* links it) and **delete** the claim (*…* in the sentence pane's
header); the queue moves on to the next item.

Rejecting is not the end: the note is visible to agents (`list_claim_reviews`), so an agent can
rewrite the sentence or replace the evidence.

### Citations without claim

The filter *Citations without claim* (the toggle in the top bar) lists every `\cite` of the manuscript that no claim covers yet
(file and line, the cite keys, the sentence; the file filter applies). It only lists: nothing is
created by itself. A row opens the sentence in the editor; **Create claim** (editors) makes a citation
claim on that sentence in one click, shows it in the queue and suggests evidence from the cited papers.

### Share-link guests

Guests of a share link read the Claims area — the queue, the sentences, the review states, the
checker's verdict and the evidence as the server shows it to guests — whatever role the link has: no
review, edit or check actions, and no drafts from a selection in its PDF.

## Validation groups

Claims fall into units you are accountable for: a research question, the threats to validity, the
numbers of the evaluation. A **validation group** collects them; a claim is in at most one group
(or *Ungrouped*). Each group has its progress (*3 of 5 verified*, rejected, changed, what the checker
says) and a **sign-off**.

- **Above the queue** the group bar: the switch *All groups* / one group / *Ungrouped* (filter counts
  and progress follow it), *Group by group* (a header row per group with its progress and sign-off;
  click it to fold the group; on hover *Sign off* and *Export*; S and the arrows then walk the queue in
  this order and skip folded groups), *Groups…* to create, rename,
  describe, reorder and delete groups (deleting leaves the claims ungrouped), and the report export.
- **G** (or *Group* in the action bar) moves the current claim to a group or into a new one.
  Ctrl/⌘-click adds claims to a selection and Shift-click selects a range; G then moves all of them.
- **In the editor** a claim card shows its group as a pill and *Move to group* (layers icon); the group
  filter under the margin's header lists each group's progress and sign-off, and picking one shows only
  that group's claims (the margin's counts follow, and the editor goes to the group's first claim
  when none is in view).

**Signing off.** Once every claim of a group is verified, a person with the editor role signs it off,
with an optional note. Until then the dialog lists what blocks it: the group's claims that are not
verified, most urgent first (rejected, text deleted, changed since review, the checker disagrees, not
reviewed yet), each with the step that resolves it; a click opens the claim in the queue.
The sign-off stores a fingerprint of the group — its name and description, which claims, what each one
says and cites, and its review state. When the group is renamed or re-described, a claim joins or
leaves it, its sentence or evidence changes, or it is reviewed again, the sign-off shows **changed
since sign-off** until someone signs it off again. If the group changed while the dialog was open, the
sign-off is refused and the dialog shows the group as it is now.
Every sign-off and revoke is kept in the group's history. Agents can create groups and move claims,
but never sign off.

**Validation report.** *Export* (per group, or in the group bar for what the switch shows) writes
the report as Markdown, LaTeX (a fragment to `\input`; it needs `longtable` and `url`), HTML (one
self-contained page) or a zip with all three and the cited excerpts under `evidence/`. Per group:
sign-off (who, when, note, current or changed) and counts; per claim: the sentence with file and
line, who verified or rejected it and when, the checker's verdict and rationale, and every evidence
item with its address, version, title, BibTeX key and the cited excerpt. Reviewers appear by their
display name. Evidence from confidential papers is listed with its address, title and key, but its
excerpt reads *excerpt withheld (confidential)*, and the checker's rationale of a claim that cites one
is left out if it quotes that evidence; share-link guests cannot export.

## Changed since verified

A review holds for exactly what you saw. With the decision the tool stores a fingerprint of the
sentence around the claim (its LaTeX source with comments, whitespace aside) and of the evidence items,
including the PDF version of each paper item. If the sentence is rewritten, evidence is added or
removed, or an item is linked again from a new PDF version afterwards, the claim shows as **changed
since review** and is back in *To verify*. If the claim changed while you were looking at it, your
decision is not recorded: the claim reloads and you decide on what it says now. Macros defined
elsewhere and included files are not part of the fingerprint.

Deleting a claim needs the editor role. A deleted claim disappears from every view, but its review
history is kept.

## Text deleted

When the claim's sentence is deleted from the text, there is nothing left to verify: the claim shows
as **text deleted** (whatever it was before), is not counted as verified, and offers *Re-attach*
instead of *Verify* and *Reject*. Re-attach opens the file; select the sentence the claim belongs to
now. Back on the same wording the earlier review holds again; on a different one it shows as changed.

## In the editor

Each claim line has a mark in the gutter; its icon and colour show the state:

| Icon | State |
|---|---|
| empty circle (grey) | unverified |
| circle with a check (green) | verified |
| circle with a cross (red) | rejected (the claim's underline turns wavy) |
| clock arrow (blue) | changed since review |
| triangle (amber) | unverified, and the checker doubts the link |
| broken link (grey) | text deleted (listed under *Orphaned* in the margin, *Text deleted* in the Claims area) |

Hovering the mark or the claim shows the state, the checker's verdict and the evidence, with
*Verify*, *Reject* and *Show card*. An open claim in the Review panel shows the same state with
verify and reject buttons and the note.

## Who may verify

Signed-in project members from the commenter role up. Share-link guests (also when they are signed
in to an account that is not a member; they read the Claims area) and agents read the states and
notes but cannot set them:
only people verify. Signing off a validation group needs the editor
role; managing groups and moving claims needs the editor role too (agents with `projects:write` may
do that, guests only read the groups).
