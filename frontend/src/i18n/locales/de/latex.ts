// Keys of the latex area, rendered as `latex.*` (merged in src/i18n/index.ts).
export default {
    hover: {
        openInReader: "In Literatur öffnen",
        unknownKey: "Nicht in der Projektbibliografie",
        unknownLabel: "Kein \\label mit diesem Namen im Projekt",
    },
    completion: {
        project: "Projekt",
        file: "Datei",
    },
    outline: {
        title: "Gliederung",
        empty: "Noch keine Abschnitte",
        untitled: "(ohne Titel)",
        figure: "Abbildung",
        table: "Tabelle",
        expand: "Aufklappen",
        collapse: "Zuklappen",
        collapseAll: "Alle zuklappen",
        expandAll: "Alle aufklappen",
    },
    bib: {
        matched: "Einem Paper der Projektliteratur zugeordnet ({how})",
        unmatched: "Keinem Paper der Projektliteratur zugeordnet",
        managed: "Aus der Literatur des Projekts (sqa-refs.bib)",
        shadowed: "Dieser Schlüssel gehört schon zu {path}; dieser Eintrag wird ignoriert",
        match: { doi: "über DOI", arxiv: "über arXiv-ID", title: "über den Titel", other: "verknüpft" },
    },
    figure: {
        uploading: "{path} wird hochgeladen …",
        uploaded: "{path} hochgeladen, Abbildung eingefügt",
        failed: "Bild-Upload fehlgeschlagen: {detail}",
    },
    evidence: {
        citing: "Zitiere …",
        cited: {
            created: "{cite} eingefügt, Claim verknüpft",
            added: "{cite} eingefügt, Beleg ergänzt",
            none: "{cite} eingefügt (kein Element für einen Claim)",
        },
        quoted: {
            created: "Zitat + {cite}, Claim verknüpft",
            added: "Zitat + {cite}, Beleg ergänzt",
            none: "Zitat + {cite} (kein Element für einen Claim)",
        },
        source: {
            created: "{name}: Claim mit dem Satz verknüpft",
            added: "{name}: Beleg zum Claim ergänzt",
            none: "{name}: hier steht kein Satz zum Verknüpfen",
        },
        failed: "Zitieren fehlgeschlagen: {detail}",
        otherProject: "Dieses Element gehört zu einem anderen Projekt",
    },
    symbols: {
        button: "Mathematisches Symbol einfügen",
        hint: "Symbol anklicken, um es an der Cursorposition einzufügen",
        groups: { greek: "Griechisch", operators: "Operatoren", relations: "Relationen", arrows: "Pfeile", misc: "Sonstige" },
    },
    actions: {
        bold: "Fett (\\textbf)",
        italic: "Kursiv (\\textit)",
    },
    spell: {
        unknown: "„{word}“ steht nicht im Wörterbuch",
        addWord: "„{word}“ zum Projektwörterbuch hinzufügen",
    },
};
