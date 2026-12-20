# Claims

A claim links a passage of your text to **evidence**: items of the project's papers (a sentence,
a figure, a table, an equation), addressed as `<paper ref>#<item key>` like everywhere else in
the tool. A reader can then open each piece of evidence in the reader and check it. The `.tex`
files stay clean: claims are stored next to the text, not as macros in it.

## Two kinds

- **Citation claim**: a passage that contains `\cite{…}`. Its cite keys are taken from the
  passage; the cited papers are where verification and evidence suggestions look first.
- **Free claim**: any passage, for example a statement you make without citing. Evidence
  suggestions search the project's papers.

Create one by selecting text and choosing *Link claim…* in the menu above the selection
(editors). The [review margin](./writing-review#the-review-margin) then opens a *New claim* card
at that line, already set up from the text around it:

- The selection contains `\cite`-like commands (`\cite`, `\citep`, `\parencite`, `\textcite`,
  …; not `\nocite`, not commented out): the kind is *Citation claim* and the cite keys are filled
  in.
- The selection has no cite, but the sentence it sits in does: also *Citation claim* with that
  sentence's keys, and *Whole sentence (with its citation)* is switched on, so the claim covers
  the sentence and its cite (switch it off to keep just your selection).
- Otherwise it is a *Free claim*; you can still switch to *Citation claim* and type keys.

You can change the kind and edit the keys (comma-separated). For a citation claim the button
reads *Save & suggest evidence*: saving immediately searches the cited papers for evidence and
lists the candidates under the claim.

## Evidence

Claims show up in two places:

- **In the review margin** beside the text, as a card on the claim's line: the status pill, the
  cite keys and a one-line evidence summary (how many items, the first paper). Click the
  claim's dotted underline or its card to focus it; the focused card shows the verdict, every
  piece of evidence (sentence text, figure or table) and the actions below.
- **In the *Claims* tab of [Literature](./related-work)**: all claims of the project with
  their file and quoted passage, filterable by status and file, followed by the unlinked
  citations and the orphaned claims.

Per claim:

- *Suggest evidence*: search the cited papers (free claims: all of the project's papers) for
  matching items; *Add as evidence* takes one.
- *Add evidence by hand*: pick one of the project's papers and search its sentences, or leave
  the search empty to list figures and tables.
- *Open in the reader* shows the item in its PDF in Literature; *Show in the source* (Claims
  tab) opens the editor with the passage selected, its card focused and marked in the PDF.
- *Drag & drop*: drop an item from the literature (reader, search hits) on the claim's card;
  dropping one into the text cites it and links the sentence as a claim with the item as
  evidence (see [Citing by drag & drop](./writing#citing-by-drag-drop)).

Evidence always records the version of the paper's PDF it was taken from. Only analysed papers
can provide evidence.

## Verification

A person checks each claim (verified / rejected with a note) in the **Claims area**; an automatic
checker judges every link first. See [Verifying claims](./verifying-claims).

*Check again now* (the robot button on a claim card in the review margin and in the Claims area)
runs that checker on this claim at once, even when nothing changed. The card shows *Checking…*,
then the checker's verdict and rationale (and the Claims area shows the same); when the check
cannot run it says why on the card, for example when the sentence was deleted (re-attach the claim
first) or your hourly allowance of model calls is used up. The checker also runs by itself a few
seconds after every change to the sentence or its evidence. The claim's status follows the
checker's verdict:

| Status | Meaning |
|---|---|
| unchecked | not verified yet |
| supported | a paper supports the claim |
| partial | partly supported, or a number in the claim does not occur in the attached evidence |
| unsupported | nothing found that supports it |
| contradicted | a paper says otherwise |
| check failed | the check could not run (the card says why) |

The check runs with your own access, so confidential papers count; agent tokens and share-link
guests cannot start it here (agents ask for one with `request_claim_check`, and have their own,
capped `verify_claim`).

## Guests and agent tokens

Share-link guests and agent tokens are external (see
[Sharing](./writing-sharing#guests-and-tokens-are-external)); they cannot use *Check again now*
or *Suggest evidence* and do not see the project agent's reasons for its suggestions (see
[Suggestions](./writing-review#suggestions)).

- **Guests** see each claim's status and its evidence as addresses and page positions, but no item
  text and no verdict. Evidence of confidential papers shows like any other; with an edit link they
  attach and remove it like any other.
- **Agent tokens** (since 2026-12-11) may link, cite, see and remove evidence of every paper of the
  project, confidential ones included. Evidence of open papers comes with its text; the text of
  confidential papers' evidence counts against the agent's excerpt budget for that paper (logged like
  any excerpt), and once that is spent the evidence shows as address and page position only.

## Citations without claim

In the [Claims area](./verifying-claims#citations-without-claim), the filter *Citations without claim*
lists every `\cite` site without a claim, with its sentence. It only lists; *Create claim* turns the
sentence into a citation claim in one click and suggests evidence for it.

## Orphaned claims

Claims (and comments and suggestions) are anchored to their passage and move with it while
anyone edits. They also survive edits that arrive from outside — a git push, a restore, an
agent — because the tool then looks for the passage again, first where it was, then anywhere
in the same file, then in the other files of the project.

A passage found again only by similarity is an **approximate position**: the editor underlines
it dashed, and the focused card shows *approximate position · NN %* with two buttons:

- *Confirm position*: the passage found is the right one; one click makes the position exact.
- *Re-attach*: pick another passage (below).

A claim becomes **orphaned** when its passage cannot be found any more: the text was deleted,
or rewritten so much that it no longer resembles the original quote. Orphaned claims are listed
under *Orphaned* with their original quote — pinned at the top of the review margin of their file
and under *Text deleted* in the Claims area; they keep their evidence. They are searched for
again after the next push or restore (a passage that came back is found then).

**Re-attach** an orphaned or approximate claim to the new wording: click *Re-attach*, select the
passage in the editor (any file of the project; the selection menu stays closed meanwhile), check
the original quote and the new passage in the review margin, and click *Re-attach here*.
*Re-attach* in the Claims area opens the claim's file first. The claim keeps
its evidence and its id. A citation claim takes the cite keys of the new passage; if the text
differs from the old quote, the status goes back to *unchecked* (the last verdict was about other
words). Re-attaching claims needs the editor role.

## In git

The claims are mirrored into the repository as `.sqa/claims.json` (see
[Sharing, git and history](./writing-sharing#claims-in-git)), evidence of confidential papers included
(its address, never its text).
