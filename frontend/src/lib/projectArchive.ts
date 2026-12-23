/**
 * Project export and import (ADR 8, docs/develop/project-archive.md): both run as worker jobs. The
 * owner starts an export in the project settings and downloads the file when the job is done; anyone
 * uploads an archive, or an ordinary LaTeX ZIP (Overleaf's download), on the project list and the import
 * job makes a new project of theirs.
 */
import { apiUrl, request } from "@/lib/api";
import { downloadFile } from "@/lib/download";
import type { Engine } from "@/lib/writing/types";

const enc = encodeURIComponent;

/** How far a running job got (the backend's `jobs.progress`). */
export interface JobProgress {
    stage?: "tables" | "files";
    done?: number;
    total?: number;
}

/** A person of the archive in the import report. */
export interface ArchivePerson {
    username: string;
    display_name: string;
    role?: string | null;
    matched?: boolean;
}

/** The import of an ordinary LaTeX ZIP (`projects/latex_import.py`): what was guessed, left out, found. */
export interface LatexImportReport {
    kind: "latex";
    project: { id: string; slug: string; title: string };
    files: number;
    /** Null when no file has a `\documentclass`. */
    main: string | null;
    /** Every file that can be the main file, the likeliest first. */
    documents: string[];
    engine: Engine | null;
    engine_from: "magic" | "latexmkrc" | "package" | "default" | null;
    notes: ("latexmkrc" | "no_main" | "nested_main")[];
    /** Entries of a `sqa-refs.bib` that went back to Literature. */
    literature: number;
    /** The project's .bib files with papers that could move to Literature. */
    bibs: { id: string; path: string; papers: number }[];
    skipped: { path: string; reason: "git" | "name" | "own" }[];
    /** Files whose older encoding became UTF-8. */
    converted: string[];
}

export interface ImportReport {
    kind?: "archive";
    project: { id: string; slug: string; title: string };
    /** The signature verified here ("signed") or an admin imported it ("admin"); else people were invited. */
    trusted: boolean;
    trust: "signed" | "admin" | "unsigned" | "not_verified";
    same_instance: boolean;
    exported_at?: string | null;
    exporter?: string | null;
    git: boolean;
    members: ArchivePerson[];
    invited: ArchivePerson[];
    by_name: ArchivePerson[];
    rows: Record<string, number>;
    dropped: Record<string, number>;
    embeddings: "kept" | "queued" | "cleared" | "none";
}

export interface ArchiveJob {
    id: number;
    status: "queued" | "running" | "done" | "failed";
    progress?: JobProgress;
    problems?: string[];
    /** Export: the file name to save and its size. */
    download?: string;
    size?: number;
    confidential?: { papers: number; sources: number };
    /** Import: what happened. */
    report?: ImportReport | LatexImportReport;
}

export const archiveApi = {
    startExport: (projectId: string) =>
        request<{ id: number }>(`/projects/${enc(projectId)}/export`, { method: "POST" }),
    exportStatus: (projectId: string, jobId: number) =>
        request<ArchiveJob>(`/projects/${enc(projectId)}/exports/${jobId}`),
    download: (projectId: string, job: ArchiveJob) =>
        downloadFile(apiUrl(`/projects/${enc(projectId)}/exports/${job.id}/file`), job.download ?? "project.sqaproj.zip"),
    startImport: (file: File) =>
        request<{ id: number }>("/projects/import", { method: "POST", body: file, query: { name: file.name.slice(-300) } }),
    importStatus: (jobId: number) => request<ArchiveJob>(`/projects/imports/${jobId}`),
};

export const POLL_MS = 1500;

/** Ask `status` until the job is done or failed; `onUpdate` sees every answer. Stops early on `signal`. */
export async function followJob(
    status: () => Promise<ArchiveJob>,
    onUpdate: (job: ArchiveJob) => void,
    opts: { signal?: AbortSignal; interval?: number; sleep?: (ms: number) => Promise<void> } = {},
): Promise<ArchiveJob | null> {
    const sleep = opts.sleep ?? ((ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms)));
    for (;;) {
        if (opts.signal?.aborted) return null;
        const job = await status();
        onUpdate(job);
        if (job.status === "done" || job.status === "failed") return job;
        await sleep(opts.interval ?? POLL_MS);
    }
}

/** 0–100 for a progress bar: tables are the first half of the work, files (blobs) the second. */
export function percent(job: ArchiveJob | null): number {
    if (!job || job.status === "queued") return 0;
    if (job.status === "done" || job.status === "failed") return 100;
    const p = job.progress ?? {};
    const share = p.total ? Math.min(1, (p.done ?? 0) / p.total) : 0;
    return Math.round(p.stage === "files" ? 50 + 50 * share : 50 * share);
}

/** Authors nobody here matches: their rows keep only their name (invited people's rows do too). */
export function unmatched(report: ImportReport): ArchivePerson[] {
    return report.by_name.filter((p) => !p.matched);
}

/** Rows the import left out because they named something the archive did not carry. */
export function droppedCount(report: ImportReport): number {
    return Object.values(report.dropped).reduce((a, b) => a + b, 0);
}
