# ADR 10: Confidential protects the PDF and its content, nothing else

Status: accepted (2026-12-20). The user set the rule that day: "confidential just means the pdf does
not leak; everything else can be considered accessible by guests and agent keys", with the line drawn
at the PDF file **and its full content** (anything that reassembles the text), and answered the
open questions the same day (end of this record).

## Context

A paper (or a project source) a project holds as *confidential* is restricted today in two
directions (ADR 3):

- **Agent tokens** see it exists and read it only in capped, budgeted excerpts (`access.budget`: per
  call `EXTERNAL_MAX_SENTENCES` / `EXTERNAL_MAX_CHARS`, a 24 h budget per user and paper, at most
  25 % of the text over all time). Besides that, much else is withheld from them: the text of its
  evidence items in claim views, the checker's decisive quote (and its rationale unless it quotes none
  of the evidence), its entry in the `sqa-refs.bib` they read unless its DOI/arXiv id is confirmed
  (`refs.left_out`), the live `sqa-refs.bib` room, its evidence in the git sidecar
  `.sqa/claims.json` and in validation reports.
- **Share-link guests** do not see that it exists: not in the literature list, not as claim
  evidence, not in the bibliography, not in group counts, reports or source lists
  (`Who.hides_confidential`, `visible_ids_sql`, `hide_confidential=`, `guest=`).

The user's rule makes most of this unnecessary. A paper's existence, metadata, BibTeX entry, the
claims that cite it and where they point are not what the flag protects; hiding them made the git copy
unbuildable (`[?]` for every confidential reference), made guests' views of claims and groups
disagree with members', and left inconsistencies (REST `POST /bib/add` refuses tokens on confidential
papers, the `assign_citation_key` tool allows them; the git sidecar refuses what REST allows).

What a guest can read of **any** paper is unchanged by this ADR: the reader, PDF, text, items and
crops are for members only, open papers included (`api/routes/project_papers.py`, `MEMBER`). The
internal chat stays members-only, notifications never carry paper content (ADR 6), and the project
archive (ADR 8) is unaffected.

## Decision

### 1. What stays protected

For a confidential paper (and a confidential source), for agent tokens and share-link guests:

- the **PDF file** and anything rendered from it as a whole (page images; `get_paper_pdf`,
  `paper.pdf`, `get_project_pdf` is the manuscript and not affected);
- the **full text** and anything that reassembles it: `get_paper_text` (403), and every text the
  tools hand out stays inside the excerpt caps and budgets of `access.budget` (excerpts, search
  snippets, `verify_claim` quotes and rationale, captions, cells, abstract — metered as today);
- for sources: raw bytes, whole content, uncapped excerpts (as today).

`access.visibility.whole_paper_allowed` / `whole_source_allowed` and `access.budget` become the one
place the flag acts on. Their guards stay unchanged
(`test_a_token_reads_at_most_a_quarter_of_a_confidential_paper_until_the_owner_resets.py`,
`test_external_excerpts_stay_within_caps.py`, `test_text_beside_excerpts_is_charged_field_by_field.py`,
the confidential-source excerpt guards).

Three restrictions are **not** about the flag and stay: evidence *notes* are blanked for all external
callers (free text that may quote any paper); an agent suggestion's replacement and rationale stay
withheld from external callers until accepted; the legacy manual `verdict` (uncapped quotes) stays
members-only.

### 2. What opens

For agent tokens and share-link guests alike (guests within what a guest may do at all, e.g. an
editor link may attach evidence, a viewer link only reads):

1. **Existence and metadata.** Confidential papers and sources are listed like open ones: title,
   authors, venue, identifiers, state, the project note, BibTeX key. `hides_confidential`,
   `visible_ids_sql`'s `NOT pp.confidential`, `project_papers.list_for/get_for/ready_ids(external)`,
   `related.holds(external)`, `sources ... hide_confidential` go. A guest still cannot open the reader
   of any paper (unchanged).
2. **Bibliography.** Every project paper's entry is in every `sqa-refs.bib`: git tree, zip, raw route,
   `read_project_file`, project search, `GET /bib`. `refs.left_out`, the `OMITTED` header and the
   `guest`/`external` filters of `build_bib`, `external_bib`, `external_files`, `visible_text`,
   `materialize.files`, `agent.read_lines`, `search_files` go; so does the static filtered copy of
   `sqa-refs.bib` for guests (`staticYFile.ts`) and the refusal of the live bib room for tokens and
   guests (`ydoc_ws._hidden_from`): the file is read-only for everyone anyway.
3. **Claims and evidence.** Confidential evidence appears in every claim view with its address,
   title, locator, version and state, in the Claims area, `list_claim_reviews`,
   `list_project_claims`, group counts and progress, the git sidecar `.sqa/claims.json` (export and
   import), and `review.changed`. Guests with an editor link attach and remove it like open evidence;
   git pushes may attach it (fixes the sidecar inconsistency); `POST /bib/add` accepts it for tokens.
   Tokens get the item's text charged against their excerpt budget (answer 1); guests get no item text
   of any paper (answer 2).
4. **Checker results.** The verdict, the checked part and the decisive item's address for everyone;
   the **rationale** for tokens and guests, filtered as for tokens today when the claim has
   confidential paper evidence (`review.quotes_none_of`: dropped only if it copies a run of six words
   of a confidential item — the rule that keeps it from becoming an uncapped text channel). Guests no
   longer lose the rationale on claims whose evidence is all open.
5. **Validation report.** Confidential evidence is listed with address, title, BibTeX key, locator
   and version (no longer "n items withheld"); its excerpt is replaced by "excerpt withheld
   (confidential)"; the rationale follows §2.4. Guests may export reports (today: refused) — *amended
   by answer 2: guests stay refused, a report quotes paper text.*
6. **Labels and texts.** The UI's confidential hints (`library.row.confidentialOn/Hint`, sources'
   `pill.confidentialHint`, `confidential.hint`), the un-flag dialog's list of what opens
   (`confidentialConfirm.ts` `EXPOSED`: only "agent tokens read it whole"), the flip commit message
   (may name the paper), the agent guide, MCP instructions and docs say: *confidential = the PDF and
   its full text stay inside; everything else is visible to agents and share-link guests.*

### 3. Invariant text

CLAUDE.md's invariant becomes: *Agent tokens and share-link guests never get a confidential paper's
PDF or full text (decision 2026-12-20, ADR 10; `access.visibility.whole_paper_allowed`): tokens read
it only in capped, budgeted excerpts and single figures/tables; everything else about it (existence,
metadata, BibTeX entry, notes, claims and evidence addresses, checker results) is visible to them.*
ADR 3 §1/§3 and ADR 2's tables get a
"since ADR 10" note.

### 4. Guards

Guards that pinned hiding (about 20, listed in the survey for this ADR: e.g.
`test_reorg_core_tokens_see_their_projects_papers_and_guests_no_confidential_ones.py`,
`test_verify_a_token_links_confidential_evidence_that_guests_never_see.py`,
`test_writing_git_and_downloads_leave_confidential_papers_out.py`,
`test_confidential_sources_are_invisible_to_guests_and_left_out_of_exports_and_git.py`, the e2e
`sources-share-link-guests-read-open-sources-and-never-see-confidential-ones.spec.ts`) are rewritten
to the new rule and renamed where the name states the old one. One new guard pins the whole rule:
`test_confidential_hides_only_the_pdf_and_full_text_from_tokens_and_guests.py` — a guest and a token
list the paper, its bib entry, its claim evidence and rationale, and are refused its PDF and full text.

## Answers (2026-12-20)

1. **Evidence item text in claim views: shown to agent tokens, charged to their budget.** A claim view
   a token reads (`list_claim_reviews`, `list_project_claims`, the claim answers of the evidence tools)
   carries the text of confidential evidence items, and every such text is charged against the user's
   per-paper excerpt budget (`access.budget`, 24 h and lifetime, audited per paper like any excerpt).
   An item whose text no longer fits keeps address, page and locator and is marked `text_withheld`.
   Guests read no item text at all (answer 2), so nothing changes for them here.
2. **Guests stay without paper content.** No reader, no PDF, no excerpts, no item text for share-link
   guests, open papers included — unchanged and not part of this rule.
3. **Confidential image sources keep their pixels inside.** An image source is the whole file, like a
   PDF: no pixels and no vision description for tokens or guests (ADR 2, unchanged).

What answer 2 changes in §2: guests get no checker rationale on any claim (§2.4: it is model text
over paper text), and no validation report export (§2.5: it quotes excerpts). Everything else in §2
holds for them.

## Amendment (2026-12-27): questions are always allowed

The user decided that agent tokens may ask anything about a confidential paper: "it should always be
possible to ask these, but there should be some classification, because just citing the whole paper
should still not be allowed, but summarizing etc. should always be allowed". Excerpts alone made an agent
stop once its quarter of a paper was used up, though it only wanted to know what the paper says.

- `ask_paper` answers from the whole paper with the server's own model. It is not charged against the
  excerpt budget and works when that is used up. Accepted with it: agents learn the substance of
  confidential papers, and many questions together can reveal much of what a paper says.
- The line stays at the text. The request is sorted first (question or reproduction, in doubt a
  question); a reproduction is refused. Independently, code compares every answer with the paper and
  copied wording is reworded or cut. How: [Agent API → Questions about a paper](../agent-api#questions-about-a-paper).
- Papers only: confidential sources and share-link guests are unchanged.

## Outcome (built 2026-12-20)

- Backend: `Who.is_guest` replaces `hides_confidential`; `refs.left_out` and the filtered bib copies
  (`external_bib`, `external_files`, `visible_text`, the guests' static copy in the editor, the live room
  refusal) are gone; `sources.service.content_refused` answers 403 `confidential` to guests for a
  confidential source's content; `access.budget.EvidenceCharger` charges confidential evidence text in
  `list_project_claims`; the sidecar exports confidential evidence and a push removes it only when its
  base listed it; the validation report lists it with its excerpt withheld; the flip commit names the
  paper either way.
- Pages: [Claim verification → Visibility](../claim-verification#visibility),
  [Writing for agents](../writing-agents), [Agent API → Exposure limits](../agent-api#exposure-limits),
  [Git bridge](../git-bridge), [Data model → The confidential flag](../data-model#the-confidential-flag).
- Guards: `test_confidential_hides_only_the_pdf_and_full_text_from_tokens_and_guests.py`,
  `test_every_copy_of_the_bib_carries_confidential_papers_entries.py`,
  `test_guests_list_confidential_sources_but_never_read_their_content.py`,
  `test_verify_tokens_and_guests_link_confidential_evidence_like_open_evidence.py`,
  `test_writing_git_carries_confidential_evidence_and_never_literature_pdfs.py`,
  `test_reorg_core_tokens_and_guests_list_their_projects_papers_confidential_ones_too.py`, the e2e
  `sources-share-link-guests-read-open-sources-and-only-the-name-of-confidential-ones.spec.ts`, and the
  rewritten report, claims and sources guards.
- UI: the confidential hints and the un-flag dialog say what the flag protects; a guest opening a
  confidential source sees its name and a note instead of the viewer (`SourceView`,
  `data-source-withheld`).
