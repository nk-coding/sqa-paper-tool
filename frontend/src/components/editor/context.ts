/**
 * Shared editor context (contract between streams E1 shell, E2 latex, G annotations).
 * Provided by ProjectEditorView via `provide(EDITOR_CTX, ctx)`; panels and Monaco
 * contributions read it with `inject(EDITOR_CTX)`. Owner: E1. Others may rely on every field
 * below; E1 may add fields but must not remove or rename any.
 */
import type { ComputedRef, InjectionKey, Ref } from "vue";
import type * as monaco from "monaco-editor";
import type * as Y from "yjs";

export type ProjectRole = "owner" | "editor" | "commenter" | "viewer";

export interface EditorFile {
    id: string;
    path: string; // project-relative, e.g. "sections/intro.tex"
    kind: "folder" | "text" | "binary";
    size: number | null;
    mime: string | null;
    generated: string | null; // e.g. "sqa-refs" → read-only
    updated_at: string;
}

export interface Diagnostic {
    severity: "error" | "warning" | "info" | "badbox";
    file: string | null; // project-relative path
    line: number | null; // 1-based
    message: string;
    raw?: string;
    source: "latex" | "bibtex" | "biber";
}

export interface Build {
    id: string;
    number: number;
    status: "running" | "success" | "failed" | "error" | "timeout";
    engine: string;
    main_path: string;
    started_at: string;
    finished_at: string | null;
    duration_ms: number | null;
    counts: { errors?: number; warnings?: number; badboxes?: number };
    diagnostics?: Diagnostic[];
    pdf_url: string | null;
    synctex_url: string | null;
    log_url: string | null;
    /** The position build's state (exact PDF marks, lib/positions); null/absent: none for this build. */
    positions?: "ready" | "pending" | "unavailable" | null;
    positions_url?: string | null;
}

/** A selection to reveal: character offsets or a 1-based line (+ optional column). */
export type Reveal = { from: number; to?: number } | { line: number; column?: number };

/** How a file is opened: `pdf` — the PDF follows the revealed passage (a search hit, a citation site);
 *  `keepFocus` — the keyboard stays where it is (a row of the Review panel), the editor only scrolls and selects. */
export interface OpenOptions {
    pdf?: boolean;
    keepFocus?: boolean;
}

/** Project event from GET /api/projects/{id}/events (SSE), see CONTRACTS-WRITING.md. */
export interface ProjectEvent {
    type: string; // "files" | "build" | "comments" | "claims" | "suggestions" | "refs" | "git" | ...
    data: Record<string, unknown>;
}

export interface EditorContext {
    projectId: string;
    title: Ref<string>;
    role: Ref<ProjectRole>;
    /** Share token when opened via /s/:token (guest), else null. Send as X-Share-Token. */
    shareToken: string | null;
    guestName: Ref<string | null>;
    files: Ref<EditorFile[]>;
    activeFileId: Ref<string | null>;
    /**
     * Open (or focus) a tab and optionally reveal a range/line: from anywhere in the project (the
     * editor comes into the main area), also before the file list or the editor are there
     * (shell/navigation.ts).
     */
    openFile(fileId: string, reveal?: Reveal, opts?: OpenOptions): void;
    openPath(path: string, reveal?: Reveal, opts?: OpenOptions): void;
    /** Monaco editor of an open file (active file if omitted). */
    getEditor(fileId?: string): monaco.editor.IStandaloneCodeEditor | null;
    /** Live Y.Text ("content") of an open file. */
    getYText(fileId: string): Y.Text | null;
    lastBuild: Ref<Build | null>;
    compile(): Promise<void>;
    /** Forward search: show this source position in the PDF. */
    revealInPdf(path: string, line: number, column?: number): void;
    /** Subscribe to project events; returns an unsubscribe function. */
    onEvent(type: string, fn: (e: ProjectEvent) => void): () => void;
    /** Open a paper item in the project's related-work reader, e.g. ("arxiv:1706.03762", "s:12"). */
    openPaperItem(paperRef: string, itemKey?: string): void;

    // ---- Added by E1 (shell) ---------------------------------------------------
    /** Who this browser is in presence/awareness (display name + cursor colour). */
    user: { name: string; color: string };
    /** role ≥ editor (may change text, files, compile settings). */
    canEdit: ComputedRef<boolean>;
    /** role ≥ commenter. */
    canComment: ComputedRef<boolean>;
    /** Root document of the project (project-relative). */
    mainPath: Ref<string>;
    /** Reload the file list now (it also follows `files` events by itself). */
    refreshFiles(): Promise<void>;
}

export const EDITOR_CTX: InjectionKey<EditorContext> = Symbol("editor-ctx");
