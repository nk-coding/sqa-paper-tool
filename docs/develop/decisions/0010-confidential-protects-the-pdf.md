# ADR 10: Confidential protects the PDF and its content, nothing else

Status: proposed (2026-12-20). The user set the rule that day: "confidential just means the pdf does
not leak; everything else can be considered accessible by guests and agent keys", with the line drawn
at the PDF file **and its full content** (anything that reassembles the text). The open questions
at the end are for the user; the build starts once this record is accepted.

## Context

A paper (or a project source) a project holds as *confidential* is restricted today in two
directions (decision 2026-12-11, docs/PLAN.md §10; ADR 3):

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
4. **Checker results.** The verdict, the checked part and the decisive item's address for everyone;
   the **rationale** for tokens and guests, filtered as for tokens today when the claim has
   confidential paper evidence (`review.quotes_none_of`: dropped only if it copies a run of six words
   of a confidential item — the rule that keeps it from becoming an uncapped text channel). Guests no
   longer lose the rationale on claims whose evidence is all open.
5. **Validation report.** Confidential evidence is listed with address, title, BibTeX key, locator
   and version (no longer "n items withheld"); its excerpt is replaced by "excerpt withheld
   (confidential)"; the rationale follows §2.4. Guests may export reports (today: refused).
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
docs/PLAN.md §10 gets an amendment pointing here; ADR 3 §1/§3 and ADR 2's tables get a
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

## Open questions (for the user)

1. **Evidence item text in claim views.** A claim's evidence on a confidential paper is one sentence
   or caption each. Listing all claims returns every such text at once, uncapped, and an editor could
   link many sentences to many claims and read the paper that way. Proposal: keep withholding the
   *text* of confidential evidence items (address, page and locator shown; the reader or the capped
   tools give the text), as today for tokens, and do the same for guests. Alternative: show it and
   charge it against the excerpt budget.
2. **Guests and excerpts.** Guests read no paper content at all today, open papers included. Should
   they get capped excerpts and single figures like tokens (a guest reader), or stay as they are?
   Proposal: stay (not part of this rule).
3. **Pixels of a confidential source image.** For papers a token gets single figures; for a
   confidential *image source* ADR 2 decided "no pixels, no vision description". Proposal: keep (an
   image source is the whole file, like a PDF).
