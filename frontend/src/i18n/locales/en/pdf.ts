// Keys of the pdf area, rendered as `pdf.*` (merged in src/i18n/index.ts).
export default {
    title: "Documents",
    kinds: {
        thesis: "Thesis",
        statement: "Statement",
    },
    uploadedState: "uploaded",
    missingState: "missing",

    upload: {
        title: "Upload {doc}",
        hint: "Drop a PDF here or click to choose a file.",
        drop: "Release to upload",
        choose: "Choose PDF",
        uploading: "Uploading {file} …",
        onlyPdf: "Only PDF files can be uploaded.",
        failed: "Upload failed: {detail}",
    },

    replace: {
        action: "Replace document",
        title: "Replace {doc}?",
        description:
            "“{file}” will be replaced by a new PDF. Page references in earlier chats then refer to the new version.",
        confirm: "Choose new file",
        cancel: "Cancel",
        uploading: "Replacing …",
    },

    outline: {
        action: "Table of contents",
        title: "Table of contents",
        empty: "This PDF has no table of contents.",
        page: "p. {page}",
    },

    addPages: {
        action: "Add page(s) to chat",
        title: "Pages as context for the chat",
        from: "From",
        to: "To",
        submit: "Add",
        invalid: "Pages 1–{max}, “from” not greater than “to”.",
    },

    selection: {
        addToChat: "Add to chat",
        copy: "Copy quote",
        copied: "Copied",
    },

    quote: {
        page: "{doc}, p. {page}",
        pages: "{doc}, pp. {from}–{to}",
    },

    loading: "Loading document …",
    loadingShare: "Loading document … {pct} %",
    pageOf: "of {total}",
    pageInput: "Page number",
    prevPage: "Previous page",
    nextPage: "Next page",
    zoomIn: "Zoom in",
    zoomOut: "Zoom out",
    fitWidth: "Fit width",
    more: "More",
    zoom: "Zoom {pct} %",
    openSearch: "Search in document (Ctrl+F)",
    download: "Download",
    downloadFailed: "Download failed – try again",

    errors: {
        notfound: "Document not found.",
        auth: "Access denied.",
        stalled:
            "The document did not arrive in full: no byte came in for 30 seconds, not on the second try either.",
        retry: "Load again",
        generic: "The document could not be loaded.",
    },

    search: {
        placeholder: "Search in document …",
        prev: "Previous hit (Shift+Enter)",
        next: "Next hit (Enter)",
        close: "Close search (Esc)",
        none: "No hits",
        indexing: "Reading the text …",
        noTextLayer:
            "This PDF has no text layer (a scan without OCR) — search and highlights find nothing in it.",
    },
};
