/**
 * Every name this application keeps in the browser's storage, in one place.
 * Prefix `sqa-papers-`. A new entry gets its name here.
 */
export const STORAGE_KEYS = {
    theme: "sqa-papers-theme",
    language: "sqa-papers-language",
    libraryFilters: "sqa-papers-library-filters",
    /** Verify mode: the sentence as LaTeX source or in the compiled PDF ("latex" | "pdf"). */
    verifySentenceView: "sqa-papers-verify-sentence-view",
    /** Project settings → Agent tokens: the agent client whose connection snippet is shown (lib/agentClients.ts). */
    agentClient: "sqa-papers-agent-client",
    /** Side rail: "labels" / "icons" once the user chose; unset = automatic (icons in the editor and on narrow windows). */
} as const;

/** `auto-save-id` of the paper page's reader/structure splitter (reka stores it under `reka:`). */
export const PAPER_COLUMNS_SAVE_ID = "sqa-papers-paper-columns";
