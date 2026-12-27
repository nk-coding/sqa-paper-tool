# Literature

Every project has one **Literature** view (rail item with the books icon) for everything
paper-related. There is no global library: papers belong to projects. Like a file explorer it
has two parts:

- the **side panel** holds the project's one paper list: the add field, a filter, the states
  as pills and the rows. Selecting a row opens the paper in the main area.
- the **main area** shows the selected paper in the reader or, with none selected, the
  overview, *Search in papers*. **Overview** (first in the reader's bar) leads from a paper back
  to it.

Clicking the active rail item folds the side panel away; the main area then offers
**Show the paper list** to bring it back.

## Papers

Each row shows title, authors, year, the cite key, how many claims of the manuscript cite
the paper, your note and a state pill (ready papers need none):

| State | Meaning |
|---|---|
| ready | Analysed: sentences, figures, tables, equations and references are citable |
| processing | The PDF is queued or being analysed |
| missing PDF | Known by identifier, no PDF yet |
| failed | The analysis failed; the reader's *Processing* tab shows why |
| partial | Analysed, but without GROBID (it was unreachable or could not read the PDF): sentences, figures and tables are citable, sections, parsed references and citations are missing. The reader's structure panel says so; an admin can re-analyse it |

The list follows the citation labels of the compiled PDF ("[1]", "[2]", …) shown in front of the
titles; papers the PDF does not cite come last. In the reader, the identifier under the title (DOI or
arXiv id) opens the paper's page in a new tab, for instance to get a missing PDF.

Filter the list by text (title, author, key, DOI, note) and by state (the pills with their
counts). The list follows changes by itself: a paper added by identifier shows its title as
soon as the metadata lookup has answered, a state pill moves on when the analysis is done.
A row's actions are in its menu: the **…** button at the row's end or a right-click on the row (a
long press on a phone) offers the BibTeX entry and, for editors, *Upload the PDF* (when it is
missing), *Add a note* / *Edit the note*, *Mark as confidential* / *No longer confidential* and
*Remove from project*. The note under the title is only shown there; a click on it opens the paper
like the rest of the row, and it is changed only through the menu.

## Search in papers

The overview's **Search in papers** searches the sentences, figures and tables of all analysed
papers of the project at once; a hit opens the reader at its place.

## Adding papers

Editors add papers in three ways:

- **One field** for a DOI, an arXiv id, a URL or a **title**. A title is looked up in the
  metadata services (Crossref, arXiv, OpenAlex); only the title leaves the house.
- **PDFs**: drop them anywhere on the side panel or use the upload button. A paper without a
  PDF gets one from the upload button on its row or in the reader, or by dropping it on the reader.
- **Import BibTeX**: paste, choose or drop a `.bib` (on the side panel, PDFs and a `.bib` in one
  drop: the PDFs are added, the import opens with the `.bib`'s entries). The preview shows for each entry whether
  an existing paper is reused, a new one is registered, or the match is ambiguous, and
  whether a PDF is there. Entries that are no paper (websites, software, whole proceedings) are listed
  but not ticked, and what could not be read as written (a key defined twice, a broken entry) is named
  with its line. Entries without a PDF appear as *missing PDF*. The papers of a `.bib` that already is a
  project file come over with [*Move to Literature*](./writing-references#move-a-bib-to-literature).

**"This paper was already uploaded — use it?"** Papers are stored once for the whole
house. Before a paper is added the tool checks (by DOI, arXiv id, title or the PDF's
checksum) whether it already exists in another project. *Use it* links the existing PDF and
analysis in one step, so nothing is uploaded or analysed twice. Which project holds it and
who uploaded it stay invisible. Notes, cite keys, claims and comments stay per project.

## Confidential papers

Mark a paper as **confidential** (lock icon on its row, switch in the reader) when it is
unpublished or under review. Confidential means its **PDF and full text stay in the platform**: the
project's agent tokens read it only in capped excerpts (never whole, never the PDF) and may ask
questions about it, which the platform's own model answers in its own words, while they may
read the other papers of the project whole, and it is never offered for reuse to other projects.
Everything else about it — title and metadata, its BibTeX entry, the claims that cite it — is visible
to agent tokens and guests of share links like any other paper (guests never open any paper's text). A PDF you upload without a DOI or arXiv id starts confidential, and so does a paper
an agent token adds without bringing its PDF: when you upload the PDF for it (perhaps your library's
licensed copy), it stays confidential until you open it. If the agent uploads the PDF itself, the paper
opens when the agent added it by DOI or arXiv id. The built-in chat of the project can still read
everything.

Editors may make a confidential paper open again. The app asks first and names what changes: agent
tokens then read its PDF and full text, not only capped excerpts. Every change of the flag, either way,
is recorded: it appears in **Git & history** as a commit of its own naming the paper, and the owner finds it under **Project
settings → General → Recent confidentiality changes**. Agent tokens cannot change the flag. In a
[copy](./writing) a paper that was confidential in the original stays confidential: only the
original's people can open it.

## Reader

Selecting a paper in the list opens the reader: the PDF beside the extracted structure (outline,
figures, tables, equations, references, processing). Rows of the structure jump to their
place; the copy button puts the agent address (`arxiv:2401.01234#fig:3`) on the clipboard.
Ctrl+F (⌘F) in the PDF searches the document, in the structure panel the rows of the open tab.
**Cite** copies `\cite{key}` to the clipboard; paste it where it belongs. The reader is for project members; share-link guests see the list only.
Links in the paper's PDF work: one into the paper (a citation, a figure, a section) scrolls there,
a web address opens in a new tab. Ctrl+wheel or a pinch zooms around the pointer.

**Citations in a paper.** Point at a citation marker in the PDF ("[34]", "(Smith et al., 2020)") and a
card says which work it means: title, authors, venue, year, DOI or arXiv link. Click the marker to
keep the card open (a link the PDF has there still jumps on click; the card is the hover). On a phone,
tap the marker. *Open* opens the work in the reader when it is a paper of the project (matched by DOI,
arXiv id, or title and year); otherwise editors *Add to Literature* it from the card. Adding also searches the work for
what backs the citing sentence: the reader then opens at the best passage with the others marked
(from a claim's evidence, they are proposed to the claim instead:
[Verifying claims](./verifying-claims#the-claims-area)). A work without a PDF yet is added and
searched once you or someone gives it its PDF; you are notified then. *Show in the
reference list* scrolls to the entry. Papers analysed without GROBID have no markers.

**BibTeX** (in the reader's header, or the braces icon when you hover a row of the list) shows the
paper's BibTeX entry as `sqa-refs.bib` holds it, to copy; editors change it there, the key
included, for this project only ([References](./writing-references)).

## References

Every paper of the project is in the generated `sqa-refs.bib` under the key its row shows
([References](./writing-references)). Citations no `.bib` file defines are warnings in the editor's
**Problems** panel, with a quick fix. The claims have an area of their own, **Claims** in the rail
([Verifying claims](./verifying-claims#the-claims-area)). The overview's former *Claims* tab leads
there, its former *References* tab to the editor.

## What leaves the house

Only identifiers and titles are sent to Crossref, arXiv or OpenAlex to fill in metadata.
PDFs and their content never leave. The tool never downloads closed-access PDFs itself.
