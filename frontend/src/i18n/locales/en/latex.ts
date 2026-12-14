// Keys of the latex area, rendered as `latex.*` (merged in src/i18n/index.ts).
export default {
    hover: {
        openInReader: "Open in Literature",
        unknownKey: "Not in the project bibliography",
        unknownLabel: "No \\label with this name in the project",
    },
    completion: {
        project: "project",
        file: "file",
    },
    outline: {
        title: "Outline",
        empty: "No sections yet",
        untitled: "(untitled)",
        figure: "Figure",
        table: "Table",
        expand: "Expand",
        collapse: "Collapse",
        collapseAll: "Collapse all",
        expandAll: "Expand all",
    },
    bib: {
        matched: "Matched to a paper of the project's literature ({how})",
        unmatched: "Not matched to a paper of the project's literature",
        managed: "From the project's literature (sqa-refs.bib)",
        shadowed: "This key is taken by {path}; this entry is ignored",
        match: { doi: "by DOI", arxiv: "by arXiv id", title: "by title", other: "linked" },
    },
    figure: {
        uploading: "Uploading {path} …",
        uploaded: "{path} uploaded, figure inserted",
        failed: "Image upload failed: {detail}",
    },
    evidence: {
        citing: "Citing …",
        cited: {
            created: "{cite} inserted, claim linked",
            added: "{cite} inserted, evidence added",
            none: "{cite} inserted (no item for a claim)",
        },
        quoted: {
            created: "Quotation + {cite}, claim linked",
            added: "Quotation + {cite}, evidence added",
            none: "Quotation + {cite} (no item for a claim)",
        },
        source: {
            created: "{name}: claim linked to the sentence",
            added: "{name}: evidence added to the claim",
            none: "{name}: no sentence here to link",
        },
        failed: "Citing failed: {detail}",
        otherProject: "This item belongs to another project",
    },
    symbols: {
        button: "Insert math symbol",
        hint: "Click a symbol to insert it at the cursor",
        groups: { greek: "Greek", operators: "Operators", relations: "Relations", arrows: "Arrows", misc: "Misc" },
    },
    actions: {
        bold: "Bold (\\textbf)",
        italic: "Italic (\\textit)",
    },
    spell: {
        unknown: "“{word}” is not in the dictionary",
        addWord: "Add “{word}” to the project dictionary",
    },
};
