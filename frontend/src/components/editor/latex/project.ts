/**
 * Project-wide LaTeX index (one per EditorContext): parsed structure of every .tex file
 * (live from open editors, else the Y.Text, else the raw file), the bibliography from
 * `GET /api/projects/{id}/bib`, the cursor of the active editor, and derived views
 * (labels, KaTeX macros, outline) for completion, hovers and the outline panel.
 */
import { shallowRef, watch, type ShallowRef } from "vue";

import type { EditorContext, EditorFile } from "@/components/editor/context";
import { writingRequest, type ShareAuth } from "@/lib/writing/http";

import { compileRoot, flattenOutline, outlineRoot, type OutlineItem } from "./outline";
import { parseLatex } from "./parseClient";
import { katexMacros, macrosKey, type KatexMacros } from "./macros";
import type { LabelInfo, LatexStructure, MacroDef } from "./structure";

/** Entry of `GET /api/projects/{id}/bib`. */
export interface BibEntry {
    key: string;
    paper_id: string | null;
    paper_ref: string | null;
    title: string | null;
    /** Names, or author objects `{name, …}` (papers and parsed .bib entries). */
    authors: (string | { name?: string | null })[] | string | null;
    year: number | string | null;
    venue: string | null;
    source: string | null;
    bib_path?: string | null;
    match?: string | null;
}

export interface FileStructure {
    fileId: string;
    path: string;
    /** `updated_at` the structure was read at, or "editor" while an editor feeds it live. */
    version: string;
    structure: LatexStructure;
}

export interface ProjectLabel extends LabelInfo { path: string; fileId: string }

export const isTexPath = (path: string) => /\.(tex|ltx)$/i.test(path);
export const IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".svg", ".pdf", ".eps", ".gif", ".webp"];

export function authorsText(authors: BibEntry["authors"], max = 3): string {
    const raw = Array.isArray(authors) ? authors : authors ? authors.split(/\s+and\s+|;\s*/) : [];
    const list = raw.map((a) => (typeof a === "string" ? a : (a?.name ?? ""))).filter(Boolean);
    return list.length > max ? `${list.slice(0, max).join(", ")} et al.` : list.join(", ");
}

export class LatexProject {
    readonly ctx: EditorContext;
    readonly entries: ShallowRef<Map<string, FileStructure>> = shallowRef(new Map());
    readonly cursor: ShallowRef<{ fileId: string; pos: number } | null> = shallowRef(null);
    /** The .tex file the outline follows: the active tab when it is one, else the last .tex tab that was. */
    readonly openTexFileId: ShallowRef<string | null> = shallowRef(null);
    readonly bib: ShallowRef<BibEntry[]> = shallowRef([]);
    private bibLoad: Promise<BibEntry[]> | null = null;
    private refreshing: Promise<void> | null = null;
    private refreshAgain = false;
    private refreshTimer: ReturnType<typeof setTimeout> | null = null;
    private cache: { key: unknown; labels: ProjectLabel[]; macros: KatexMacros; macrosKey: string } | null = null;

    constructor(ctx: EditorContext) {
        this.ctx = ctx;
        ctx.onEvent("refs", () => void this.reloadBib());
        ctx.onEvent("files", () => this.scheduleRefresh());
        watch(ctx.files, () => this.scheduleRefresh());
        watch([ctx.activeFileId, ctx.files], ([id, files]) => {
            const file = id ? files.find((f) => f.id === id) : undefined;
            if (file && isTexPath(file.path)) this.openTexFileId.value = file.id;
        }, { immediate: true });
        this.scheduleRefresh(0);
    }

    get auth(): ShareAuth {
        return { shareToken: this.ctx.shareToken, guestName: this.ctx.guestName.value };
    }

    private put(entry: FileStructure): void {
        const next = new Map(this.entries.value);
        next.set(entry.fileId, entry);
        this.entries.value = next;
    }

    /** An open editor publishes its latest parse (keeps the index live while typing). */
    setFromEditor(file: EditorFile, structure: LatexStructure): void {
        const path = this.ctx.files.value.find((f) => f.id === file.id)?.path ?? file.path; // survives renames
        this.put({ fileId: file.id, path, version: "editor", structure });
    }

    /** The editor closed: the next refresh reads the file again. */
    releaseEditor(fileId: string): void {
        const e = this.entries.value.get(fileId);
        if (e?.version === "editor") this.put({ ...e, version: "" });
    }

    setCursor(fileId: string, pos: number): void {
        const c = this.cursor.value;
        if (!c || c.fileId !== fileId || c.pos !== pos) this.cursor.value = { fileId, pos };
    }

    scheduleRefresh(delay = 400): void {
        if (this.refreshTimer) clearTimeout(this.refreshTimer);
        this.refreshTimer = setTimeout(() => void this.refresh(), delay);
    }

    /** Re-read every .tex file whose version changed; drop files that no longer exist. */
    async refresh(): Promise<void> {
        if (this.refreshing) {
            this.refreshAgain = true;
            return this.refreshing;
        }
        this.refreshing = this.refreshOnce().finally(() => {
            this.refreshing = null;
            if (this.refreshAgain) {
                this.refreshAgain = false;
                this.scheduleRefresh(0);
            }
        });
        return this.refreshing;
    }

    private async refreshOnce(): Promise<void> {
        const files = this.ctx.files.value.filter((f) => f.kind === "text" && isTexPath(f.path));
        const ids = new Set(files.map((f) => f.id));
        if ([...this.entries.value.keys()].some((id) => !ids.has(id))) {
            this.entries.value = new Map([...this.entries.value].filter(([id]) => ids.has(id)));
        }
        for (const file of files) {
            const known = this.entries.value.get(file.id);
            if (known?.version === "editor") {
                if (known.path !== file.path) this.put({ ...known, path: file.path });
                continue;
            }
            if (this.ctx.getEditor(file.id)) continue; // its editor publishes the parse itself
            if (known?.version === file.updated_at && known.path === file.path) continue;
            const text = await this.readText(file);
            if (text === null || this.entries.value.get(file.id)?.version === "editor") continue;
            this.put({ fileId: file.id, path: file.path, version: file.updated_at, structure: await parseLatex(text) });
        }
    }

    /** A file's text: live from its Y.Text when open, else the stored file (null when unreadable). */
    async readText(file: EditorFile): Promise<string | null> {
        const live = this.ctx.getYText(file.id);
        if (live) return live.toString();
        try {
            const raw = await writingRequest<unknown>(`/projects/${this.ctx.projectId}/files/${file.id}/raw`, {}, this.auth);
            return typeof raw === "string" ? raw : JSON.stringify(raw);
        } catch {
            return null;
        }
    }

    loadBib(): Promise<BibEntry[]> {
        this.bibLoad ??= writingRequest<BibEntry[]>(`/projects/${this.ctx.projectId}/bib`, {}, this.auth)
            .then((list) => (this.bib.value = Array.isArray(list) ? list : []))
            .catch(() => this.bib.value);
        return this.bibLoad;
    }

    reloadBib(): Promise<BibEntry[]> {
        this.bibLoad = null;
        return this.loadBib();
    }

    bibEntry(key: string): BibEntry | undefined {
        return this.bib.value.find((b) => b.key === key);
    }

    private derived() {
        const key = this.entries.value;
        if (this.cache?.key === key) return this.cache;
        const labels: ProjectLabel[] = [];
        const defs = new Map<string, MacroDef>();
        for (const e of key.values()) {
            for (const l of e.structure.labels) labels.push({ ...l, path: e.path, fileId: e.fileId });
            for (const m of e.structure.macros) defs.set(m.name, m);
        }
        this.cache = { key, labels, macros: katexMacros(defs.values()), macrosKey: macrosKey(defs.values()) };
        return this.cache;
    }

    labels(): ProjectLabel[] {
        return this.derived().labels;
    }

    /** `\newcommand`/`\def`/`\DeclareMathOperator` definitions of the whole project as KaTeX macros. */
    macros(): KatexMacros {
        return this.derived().macros;
    }

    /** Stable key of {@link macros} (render caches, widget equality). */
    macrosKey(): string {
        return this.derived().macrosKey;
    }

    mainPath(): string | null {
        const entries = [...this.entries.value.values()];
        for (const candidate of [this.ctx.mainPath?.value, this.ctx.lastBuild.value?.main_path]) {
            if (candidate && entries.some((e) => e.path === candidate)) return candidate;
        }
        const withClass = entries.filter((e) => e.structure.documentClass).map((e) => e.path).sort();
        if (withClass.includes("main.tex")) return "main.tex";
        return withClass[0] ?? entries.map((e) => e.path).sort()[0] ?? null;
    }

    /** The root document the open file belongs to (outline.ts `outlineRoot`). */
    outlineRootPath(openFileId: string | null = this.openTexFileId.value): string | null {
        const openPath = openFileId ? (this.entries.value.get(openFileId)?.path ?? null) : null;
        return outlineRoot([...this.entries.value.values()], this.mainPath(), openPath);
    }

    /**
     * The root document to compile for the open file (outline.ts `compileRoot`). Files open in an editor are
     * parsed from their text as it is now: the index has a just opened one as empty until its text arrives,
     * and one being typed in as it was before the last debounce. Call it once the open editors have synced.
     */
    async openDocument(shown: string | null): Promise<string | null> {
        const openId = this.openTexFileId.value;
        await this.refresh();
        const files = this.ctx.files.value.filter((f) => f.kind === "text" && isTexPath(f.path));
        const read = await Promise.all(files.map(async (f) => {
            const live = this.ctx.getYText(f.id);
            const structure = live?.length ? await parseLatex(live.toString()) : this.entries.value.get(f.id)?.structure;
            return structure ? [{ fileId: f.id, path: f.path, structure }] : [];
        }));
        const openPath = files.find((f) => f.id === openId)?.path ?? null;
        return compileRoot(read.flat(), this.ctx.mainPath.value, openPath, shown);
    }

    /** Outline of {@link outlineRootPath}. */
    outline(rootPath: string | null = this.outlineRootPath()): OutlineItem[] {
        return flattenOutline([...this.entries.value.values()], rootPath);
    }
}

const projects = new WeakMap<EditorContext, LatexProject>();
const byId = new Map<string, WeakRef<LatexProject>>();

/** The shared index of a project (created on first use). */
export function latexProject(ctx: EditorContext): LatexProject {
    let p = projects.get(ctx);
    if (!p) {
        p = new LatexProject(ctx);
        projects.set(ctx, p);
        byId.set(ctx.projectId, new WeakRef(p));
    }
    return p;
}

/** The index of a project opened on this page, by id (Monaco commands only carry plain values). */
export function latexProjectById(projectId: string): LatexProject | null {
    return byId.get(projectId)?.deref() ?? null;
}
