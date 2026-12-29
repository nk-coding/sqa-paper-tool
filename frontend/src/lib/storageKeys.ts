/**
 * Every name this application keeps in the browser's storage, in one place.
 * Prefix `sqa-papers-`. A new entry gets its name here.
 */
export const STORAGE_KEYS = {
    theme: "sqa-papers-theme",
    language: "sqa-papers-language",
    libraryFilters: "sqa-papers-library-filters",
    /** Verify mode: the sentence in its source or in the compiled PDF ("source" | "pdf"; older values
     *  "latex" | "document" are read as these, useSentenceMark.ts). */
    verifySentenceView: "sqa-papers-verify-sentence-view",
    /** Verify's PDF view marks every listed claim in its state's colour (ADR 9). */
    verifyMarkAll: "sqa-papers-verify-mark-all",
    /** Verify mode: the queue grouped under a header row per validation group ("1") or flat. */
    verifyByGroup: "sqa-papers-verify-by-group",
    /** Project settings → Agent tokens: the agent client whose connection snippet is shown (lib/agentClients.ts). */
    agentClient: "sqa-papers-agent-client",
    /** Git & history: "Don't show again" of the git sign-in setup; per browser, as every computer needs it once (lib/gitLogin.ts). */
    gitSetupHidden: "sqa-papers-git-setup-hidden",
    /** sessionStorage: set by an explicit sign-out, so /login shows its button instead of signing straight back in. */
    signedOut: "sqa-papers-signed-out",
    /** sessionStorage: when /login last sent this tab to the OIDC provider on its own (lib/autoSignIn.ts). */
    autoSignInAt: "sqa-papers-auto-sign-in-at",
    /** Editor: "Track changes" switched on by this person, per project (+ project id; lib/trackChanges/mode.ts). */
    trackChangesPrefix: "sqa-papers-track-changes-",
    /** Prefix; + project id: the editor outline's collapsed rows per root document (latex/outlineFold.ts). */
    outlineFolds: "sqa-papers-outline-folds-",
    /** Prefix; + user id: the project list's tag filter, grouping and collapsed groups (lib/projectTags.ts). */
    projectTagViewPrefix: "sqa-papers-project-tags-",
    /** Side rail: "labels" / "icons" once the user chose; unset = automatic (icons in the editor and on narrow windows). */
} as const;

/** `auto-save-id` of the paper page's reader/structure splitter (reka stores it under `reka:`). */
export const PAPER_COLUMNS_SAVE_ID = "sqa-papers-paper-columns";
