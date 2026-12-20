# References

References come from the project's papers ([Literature](./related-work)). Every paper of the
project goes into the generated file `sqa-refs.bib`. The Article template already has
`\bibliography{sqa-refs}`; with biblatex use `\addbibresource{sqa-refs.bib}`. Each paper's key
shows on its row in the Literature list and in its BibTeX entry; typing `\cite{` in the editor
offers the keys. Citations no `.bib` file defines are warnings in the **Problems** panel below the
editor (below).

**Managed keys** (`sqa-refs.bib`). Every paper gets its citation key once and keeps it, even
when its metadata changes later or it is removed from the project and added again. The key is
the one from the paper's imported BibTeX entry when that is free, else one is generated as
`<author><year><word>`. Only you change it, in the paper's BibTeX entry (below). The file is
read-only and rewritten by the tool; changes you make to it would be lost, so the editor does not
allow them.

**A paper's BibTeX entry.** *BibTeX* in the paper's header (or the braces icon when you hover a
paper in the Literature list) shows the paper's entry exactly as `sqa-refs.bib` holds it, with a
copy button. Editors change it right there: type, fields, braces (`{{BERT}}` stays as written)
and the key; *Save* checks that the text is exactly one entry and marks the line of a mistake
("Line 3: …"). The edited entry belongs to **this project only**: other projects holding the same
paper keep theirs, and it stays when the paper's metadata changes later. *Reset to generated*
drops it, so the entry is made from the metadata again (the key stays; an imported entry counts as
edited and is dropped too). Viewers and guests only read the entry (of every paper, confidential ones
included: an entry is metadata, not the paper).

- **A new key** must be free: no other paper's key (including keys still reserved for papers that
  left the project) and no entry of any `.bib` file.
- **A key the manuscript cites** changes only if you tick *Rename every citation … too*: every
  `\cite` of the old key in every `.tex` file is rewritten (comments are left alone), live in open
  editors, and claims follow. Without it nothing changes and the message names the files.
- **A paper cited through your own .bib file** shows that entry read-only, with *Open file* to edit
  it in place.

Agents with a project token read the entry with `get_paper_bibtex` and, with `projects:write`,
change it with `set_paper_bibtex` (`rename_citations` for a cited key) and `reset_paper_bibtex`
([MCP](../agents/mcp)).

**Your own .bib files** keep working: BibTeX sees every `.bib` file you cite. Their entries are
matched to the project's papers by DOI, then arXiv id, then title (and year). Matched entries count for
claims and verification like managed ones. If a key exists both in `sqa-refs.bib` and in your
file, the managed one wins in the tool.

## Unresolved citations

`\cite` keys that no `.bib` file of the project defines are listed first among the warnings of the
**Problems** panel ([Compiling](./writing-compile#build-status-and-problems)), with every place
they occur (click to jump). The *Quick fix* (the wrench; editors, not guests) resolves one:

- *Find the paper among this project's papers…* gives that paper the key, or
- type a DOI, arXiv id or title and *Register*: the paper is added to the project
  (shown as missing its PDF in [Literature](./related-work) until one is uploaded).

Either way the paper is added to `sqa-refs.bib` **under the key you already cite**, so the text
needs no change. That fails if the key already belongs to another reference, or if the paper is
already cited under a different key (change that key in the paper's BibTeX entry instead); the
message says which.
