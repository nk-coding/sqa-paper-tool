// BibTeX import into a project's related work (keys keep the historic `collections` namespace).
export default {
    bibtex: {
        title: "Import BibTeX",
        hint: "Paste a .bib file, choose or drop one. Entries are matched by DOI, arXiv id and title; papers already in the house are reused with their PDF and analysis.",
        choose: "Choose .bib file",
        drop: "Drop a .bib file here",
        preview: "Preview",
        commit: "Import {n} entries",
        match: { existing: "reuse", new: "new", ambiguous: "ambiguous" },
        needsPdf: "missing PDF",
        hasPdf: "PDF",
    },
};
