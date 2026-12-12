// Keys of the pdf area, rendered as `pdf.*` (merged in src/i18n/index.ts).
export default {
    title: "Dokumente",
    kinds: {
        thesis: "Arbeit",
        statement: "Stellungnahme",
    },
    uploadedState: "hochgeladen",
    missingState: "fehlt noch",

    upload: {
        title: "{doc} hochladen",
        hint: "PDF hierher ziehen oder klicken, um eine Datei auszuwählen.",
        drop: "Loslassen zum Hochladen",
        choose: "PDF auswählen",
        uploading: "{file} wird hochgeladen …",
        onlyPdf: "Nur PDF-Dateien können hochgeladen werden.",
        failed: "Hochladen fehlgeschlagen: {detail}",
    },

    replace: {
        action: "Dokument ersetzen",
        title: "{doc} ersetzen?",
        description:
            "„{file}“ wird durch eine neue PDF-Datei ersetzt. Seitenangaben in bisherigen Chats beziehen sich dann auf die neue Fassung.",
        confirm: "Neue Datei wählen",
        cancel: "Abbrechen",
        uploading: "Wird ersetzt …",
    },

    outline: {
        action: "Inhaltsverzeichnis",
        title: "Inhaltsverzeichnis",
        empty: "Dieses PDF hat kein Inhaltsverzeichnis.",
        page: "S. {page}",
    },

    addPages: {
        action: "Seite(n) zum Chat hinzufügen",
        title: "Seiten als Kontext für den Chat",
        from: "Von",
        to: "Bis",
        submit: "Hinzufügen",
        invalid: "Seiten 1–{max}, „von“ nicht größer als „bis“.",
    },

    selection: {
        addToChat: "Zum Chat hinzufügen",
        copy: "Zitat kopieren",
        copied: "Kopiert",
    },

    quote: {
        page: "{doc}, S. {page}",
        pages: "{doc}, S. {from}–{to}",
    },

    loading: "Dokument wird geladen …",
    loadingShare: "Dokument wird geladen … {pct} %",
    pageOf: "von {total}",
    pageInput: "Seitenzahl",
    prevPage: "Vorherige Seite",
    nextPage: "Nächste Seite",
    zoomIn: "Vergrößern",
    zoomOut: "Verkleinern",
    fitWidth: "Breite anpassen",
    more: "Mehr",
    zoom: "Zoom {pct} %",
    openSearch: "Im Dokument suchen (Strg+F)",
    download: "Herunterladen",
    downloadFailed: "Herunterladen fehlgeschlagen – erneut versuchen",

    errors: {
        notfound: "Dokument nicht gefunden.",
        auth: "Zugriff verweigert.",
        stalled:
            "Das Dokument kam nicht vollständig an: 30 Sekunden lang ist kein Byte eingetroffen, auch nicht beim zweiten Versuch.",
        retry: "Erneut laden",
        generic: "Das Dokument konnte nicht geladen werden.",
    },

    search: {
        placeholder: "Im Dokument suchen …",
        prev: "Vorheriger Treffer (Umschalt+Enter)",
        next: "Nächster Treffer (Enter)",
        close: "Suche schließen (Esc)",
        none: "Keine Treffer",
        indexing: "Text wird gelesen …",
        noTextLayer:
            "Dieses PDF hat keinen Textlayer (Scan ohne OCR) — Suche und Markierungen finden darin nichts.",
    },
};
