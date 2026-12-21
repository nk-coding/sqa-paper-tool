// BibTeX-Import in die verwandten Arbeiten eines Projekts (Schlüssel im alten Namensraum `collections`).
export default {
    bibtex: {
        title: "BibTeX importieren",
        hint: "Eine .bib-Datei einfügen, auswählen oder ablegen. Einträge werden über DOI, arXiv-ID und Titel zugeordnet; vorhandene Paper werden mit PDF und Analyse wiederverwendet.",
        choose: ".bib-Datei wählen",
        drop: "Eine .bib-Datei hier ablegen",
        preview: "Vorschau",
        commit: "{n} Einträge importieren",
        match: { existing: "wiederverwenden", new: "neu", ambiguous: "mehrdeutig" },
        needsPdf: "PDF fehlt",
        hasPdf: "PDF",
    },
};
