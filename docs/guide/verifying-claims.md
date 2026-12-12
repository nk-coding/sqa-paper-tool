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
  They are told to link every sentence that states something about the literature, cited or not.
- **The project chat** names the evidence for each sentence of an edit it proposes; when you accept
  the suggestion, the sentences become claims with that evidence.
- **People** link claims in the editor (*Link claim…*) or by dragging an item from the reader into
  the text.

## The checker

A few seconds after a link is made or changed, an internal model (the **checker**) reads the
sentence and the linked passages and judges the link:

| Verdict | Meaning |
|---|---|
| supports | the passages say what the sentence says (numbers included) |
| partly supports | some of it is there, some is missing or weaker |
| does not support | the passages do not say this, or contradict it |
| cannot judge | no evidence, or evidence without text |

It names the **decisive** passage (starred) and gives a short rationale. When a link does not hold
and the sentence cites papers of the project, the checker looks for a better passage in them and
links it itself (shown as *linked by the checker*). It never removes evidence and never changes a
link a person has verified. *Check now* runs it again on demand.

The checker also reads the sentences agents wrote: a sentence that reads like a statement about
other work but has no evidence is listed as an **unsupported statement**.

## Verify mode

**Verify claims** in the project rail (the list-with-checkmarks icon) opens the queue: every claim
and unsupported statement in reading order (the main file from the top, `\input` files where they
are included).

- **Left**: the queue with a filter — *To verify* (unverified or changed), *Unverified*, *Changed*,
  *Rejected*, *Verified*, *Checker disagrees*, *Unsupported* (no evidence, plus the unsupported
  statements), *All* — and the progress (*12 of 40 verified*).
- **Middle**: the sentence in its source, a few lines around it with the sentence marked, file and
  line; the checker's verdict and rationale; the review so far (who, when, note). The switch
  *LaTeX | PDF* in the pane's header shows the sentence in the compiled manuscript instead, its
  words marked, and follows the queue as you walk it; the choice is remembered in this browser.
  Without a build that has a PDF and SyncTeX data for the sentence, the source is shown with a hint.
- **Right**: the evidence — paper, item, page, who linked it — and the PDF page of the selected
  item with the passage highlighted.

Keys (not while typing in a field):

| Key | Action |
|---|---|
| V | verify the link, go to the next |
| R | reject: type a note (what is wrong, what should change), Ctrl+Enter |
| S or → | skip to the next |
| ← | back |
| E | open the sentence in the editor |
| A | add evidence: search the project's papers, pick an item |
| D | (unsupported statement) dismiss: it needs no evidence |

Rejecting is not the end: the note is visible to agents (`list_claim_reviews`), so an agent can
rewrite the sentence or replace the evidence.

## Changed since verified

A review holds for exactly what you saw. With the decision the tool stores a fingerprint of the
sentence (whitespace aside) and of the evidence items. If the sentence is rewritten or evidence is
added or removed afterwards, the claim shows as **changed since review** and is back in *To verify*.

## In the editor

Each claim line has a mark in the gutter; its icon and colour show the state:

| Icon | State |
|---|---|
| empty circle (grey) | unverified |
| circle with a check (green) | verified |
| circle with a cross (red) | rejected (the claim's underline turns wavy) |
| clock arrow (blue) | changed since review |
| triangle (amber) | unverified, and the checker doubts the link |

Hovering the mark or the claim shows the state, the checker's verdict and the evidence, with
*Verify*, *Reject* and *Show card*. The claim cards in the review margin show the same state with
verify and reject buttons and the note.

## Who may verify

Signed-in project members from the commenter role up. Share-link guests and agents read the states
and notes but cannot set them: only people verify.
