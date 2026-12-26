/**
 * The admin overview of project resource demands (`GET /api/admin/projects/usage`,
 * docs/develop/deployment.md "Project usage overview"): its shape, the sort keys and the totals row.
 * A project is only a three-character title prefix and its owner; the server truncates.
 */
import { request } from "@/lib/api";
import { formatBytes } from "@/lib/format";

export interface ModelTokens {
    model: string;
    prompt_30d: number;
    completion_30d: number;
    prompt: number;
    completion: number;
}

export interface LlmFigures {
    prompt_30d: number;
    completion_30d: number;
    prompt: number;
    completion: number;
    models: ModelTokens[];
}

export interface ProjectUsage {
    title_prefix: string;
    owner: { username: string; display_name: string };
    storage: { files: number; bytes: number; paper_files: number; paper_bytes: number };
    git_bytes: number;
    llm: LlmFigures;
    builds: { count_30d: number; ms_30d: number; ms_total: number };
    agents: { calls_30d: number; chars_30d: number };
}

export interface UsageOverview {
    window_days: number;
    git_cache_seconds: number;
    quota: { project_max_mb: number; project_max_files: number; git_repo_max_mb: number };
    /** Really used by the server: every stored file once, however many projects hold it. */
    disk: { blob_bytes: number; database_bytes: number };
    projects: ProjectUsage[];
    unattributed_llm: LlmFigures;
}

export function loadUsage(): Promise<UsageOverview> {
    return request<UsageOverview>("/admin/projects/usage");
}

export type SortKey = "storage" | "git" | "tokens30d" | "tokens" | "builds" | "agents";
export const SORT_KEYS: SortKey[] = ["storage", "git", "tokens30d", "tokens", "builds", "agents"];

/** The number a column sorts by. */
export function sortValue(row: ProjectUsage, key: SortKey): number {
    switch (key) {
        case "storage": return row.storage.bytes + row.storage.paper_bytes;
        case "git": return row.git_bytes;
        case "tokens30d": return row.llm.prompt_30d + row.llm.completion_30d;
        case "tokens": return row.llm.prompt + row.llm.completion;
        case "builds": return row.builds.count_30d;
        case "agents": return row.agents.chars_30d;
    }
}

/** Rows sorted by `key`, largest first unless `ascending`; ties keep the owner's name order. */
export function sortRows(rows: ProjectUsage[], key: SortKey, ascending = false): ProjectUsage[] {
    const sign = ascending ? 1 : -1;
    return [...rows].sort((a, b) => sign * (sortValue(a, key) - sortValue(b, key))
        || a.owner.username.localeCompare(b.owner.username) || a.title_prefix.localeCompare(b.title_prefix));
}

function addModels(into: Map<string, ModelTokens>, models: ModelTokens[]) {
    for (const m of models) {
        const sum = into.get(m.model) ?? { model: m.model, prompt_30d: 0, completion_30d: 0, prompt: 0, completion: 0 };
        sum.prompt_30d += m.prompt_30d;
        sum.completion_30d += m.completion_30d;
        sum.prompt += m.prompt;
        sum.completion += m.completion;
        into.set(m.model, sum);
    }
}

/** The totals row: every project summed, plus model calls tied to no project. Its storage counts a
 *  file once per project that holds it; what the server really uses is `UsageOverview.disk`. */
export function totals(overview: UsageOverview): Omit<ProjectUsage, "title_prefix" | "owner"> {
    const models = new Map<string, ModelTokens>();
    const out = {
        storage: { files: 0, bytes: 0, paper_files: 0, paper_bytes: 0 },
        git_bytes: 0,
        llm: { prompt_30d: 0, completion_30d: 0, prompt: 0, completion: 0, models: [] as ModelTokens[] },
        builds: { count_30d: 0, ms_30d: 0, ms_total: 0 },
        agents: { calls_30d: 0, chars_30d: 0 },
    };
    for (const row of [...overview.projects, { llm: overview.unattributed_llm }] as Partial<ProjectUsage>[]) {
        if (row.storage) for (const k of Object.keys(out.storage) as (keyof typeof out.storage)[]) out.storage[k] += row.storage[k];
        out.git_bytes += row.git_bytes ?? 0;
        if (row.llm) {
            out.llm.prompt_30d += row.llm.prompt_30d;
            out.llm.completion_30d += row.llm.completion_30d;
            out.llm.prompt += row.llm.prompt;
            out.llm.completion += row.llm.completion;
            addModels(models, row.llm.models);
        }
        if (row.builds) for (const k of Object.keys(out.builds) as (keyof typeof out.builds)[]) out.builds[k] += row.builds[k];
        if (row.agents) for (const k of Object.keys(out.agents) as (keyof typeof out.agents)[]) out.agents[k] += row.agents[k];
    }
    out.llm.models = [...models.values()].sort((a, b) => a.model.localeCompare(b.model));
    return out;
}

function numberTag(locale: string): string {
    return locale === "de" ? "de-DE" : "en-US";
}

/** "950", "12.3k", "4.1M" tokens (or characters). */
export function formatCount(n: number, locale: string): string {
    const fmt = (v: number) => new Intl.NumberFormat(numberTag(locale), { maximumFractionDigits: 1 }).format(v);
    if (n >= 1_000_000) return `${fmt(n / 1_000_000)}M`;
    if (n >= 1000) return `${fmt(n / 1000)}k`;
    return fmt(n);
}

/** "45 s", "12 min", "3.5 h" of build time. */
export function formatDuration(ms: number, locale: string): string {
    const fmt = (v: number) => new Intl.NumberFormat(numberTag(locale), { maximumFractionDigits: 1 }).format(v);
    const s = ms / 1000;
    if (s < 60) return `${fmt(Math.round(s))} s`;
    if (s < 3600) return `${fmt(Math.round(s / 60))} min`;
    return `${fmt(s / 3600)} h`;
}

/** Share of a quota in percent, rounded, at least 1 when anything is used. */
export function quotaPercent(bytes: number, maxMb: number): number {
    if (maxMb <= 0 || bytes <= 0) return 0;
    return Math.max(1, Math.round((bytes / (maxMb * 1024 * 1024)) * 100));
}

export { formatBytes };
