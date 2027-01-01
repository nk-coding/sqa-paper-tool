/**
 * Typed client for the writing-project routes: projects, files, share links, events; compile,
 * builds, word count; git info, history, versions. Guests of a shared project pass their {@link ShareAuth}:
 * requests carry X-Share-Token, direct URLs (PDF, downloads, EventSource) `?share=`.
 */
import type { CiteLabels } from "@/lib/citeLabels";
import { apiUrl } from "@/lib/api";
import type { SuggestionPreview } from "@/lib/suggestionPreview";
import { shareQuery, writingRequest, type ShareAuth } from "./http";
import type {
    Build, Commit, CommitDiff, ConfidentialityChange, CompileTarget, EditorFile, GitInfo, Member, MemberCandidate,
    MyInvitation, Project, ProjectInvitation, ProjectPatch, ProjectRole,
    ProjectSummary, ProjectTemplate, ProjectToken, ProjectVersion, ReviewRule, ShareLink, ShareResolve, ShareRole, UploadResult,
    WordCount,
} from "./types";
import type { ExcerptBudgetUse } from "./types";
import type { AuditRow, TokenScope } from "@/types";
import type { ProjectTag, ProjectTagUse, TagColour } from "@/lib/projectTags";

export { shareHeaders, shareQuery, writingRequest, type ShareAuth } from "./http";

const enc = encodeURIComponent;

/** Encode a project-relative path segment by segment (keeps the slashes). */
export function encodePath(path: string): string {
    return path.split("/").map(enc).join("/");
}

/** `/api<path>` plus `?share=` for guests — for URLs the browser loads itself. */
export function directUrl(path: string, auth?: ShareAuth | null, query: Record<string, string> = {}): string {
    const url = apiUrl(path, query);
    const share = shareQuery(auth);
    if (!share) return url;
    return url + (url.includes("?") ? "&" : "?") + share;
}

/** Routes that are not bound to one project. */
export const projectsApi = {
    list: () => writingRequest<ProjectSummary[]>("/projects"),
    /** `manuscript: false` = "related work only": no files until a manuscript is added. */
    create: (title: string, template: ProjectTemplate = "article", manuscript = true) =>
        writingRequest<Project>("/projects", { body: manuscript ? { title, template } : { title, manuscript: false } }),
    /** The caller's agent tokens across all projects, read-only (global settings). */
    allTokens: () => writingRequest<ProjectToken[]>("/tokens"),
    /** A copy owned by the caller (owners only): files, references and claims; no members, links or comments. */
    copy: (id: string, title: string) => writingRequest<Project>(`/projects/${enc(id)}/copy`, { body: { title } }),
    /** Owners only: the latest flips of the confidential flag, newest first (ADR 3 §3). */
    confidentialityChanges: (id: string) =>
        writingRequest<ConfidentialityChange[]>(`/projects/${enc(id)}/confidentiality-changes`),
    update: (id: string, patch: ProjectPatch) =>
        writingRequest<Project>(`/projects/${enc(id)}`, { method: "PATCH", body: patch }),
    remove: (id: string) => writingRequest<void>(`/projects/${enc(id)}`, { method: "DELETE" }),
    /** The caller's pending invitations (ADR 3 §11); accepting joins the project. */
    invitations: () => writingRequest<MyInvitation[]>("/invitations"),
    acceptInvitation: (id: string) => writingRequest<Project>(`/invitations/${enc(id)}/accept`, { method: "POST" }),
    declineInvitation: (id: string) => writingRequest<void>(`/invitations/${enc(id)}/decline`, { method: "POST" }),
    /** The four-eyes rule (owner only, ADR 3 §5). */
    setReviewRule: (id: string, rule: ReviewRule) =>
        writingRequest<Project>(`/projects/${enc(id)}/review-rule`, { method: "PUT", body: { review_rule: rule } }),
    /** Public, token-gated: what a share link opens. */
    resolveShare: (token: string) =>
        writingRequest<ShareResolve>(`/share/${enc(token)}`, { quiet401: true }),
};

/** The caller's personal project tags (`/api/me/…`, session only; nobody else sees them). */
export const tagsApi = {
    list: () => writingRequest<ProjectTagUse[]>("/me/tags"),
    create: (name: string, colour: TagColour) => writingRequest<ProjectTag>("/me/tags", { body: { name, colour } }),
    update: (id: string, patch: { name?: string; colour?: TagColour }) =>
        writingRequest<ProjectTag>(`/me/tags/${enc(id)}`, { method: "PATCH", body: patch }),
    remove: (id: string) => writingRequest<void>(`/me/tags/${enc(id)}`, { method: "DELETE" }),
    /** Replaces the caller's tags on a project they are a member of. */
    setForProject: (projectId: string, tagIds: string[]) =>
        writingRequest<ProjectTag[]>(`/me/projects/${enc(projectId)}/tags`, { method: "PUT", body: { tag_ids: tagIds } }),
};

/** Project, members, files, share links and events. */
function projectRoutes(base: string, auth: ShareAuth | null) {
    const req = <T>(path: string, opts = {}) => writingRequest<T>(base + path, opts, auth);
    return {
        get: () => req<Project>(""),
        update: (patch: ProjectPatch) => req<Project>("", { method: "PATCH", body: patch }),
        members: () => req<Member[]>("/members"),
        setMember: (userId: string, role: ProjectRole) =>
            req<Member[]>(`/members/${enc(userId)}`, { method: "PUT", body: { role } }),
        removeMember: (userId: string) => req<void>(`/members/${enc(userId)}`, { method: "DELETE" }),
        memberCandidates: (q: string) => req<MemberCandidate[]>("/member-candidates", { query: { q } }),
        /** Owner: pending invitations; inviting is the only way to add someone (ADR 3 §11). */
        invitations: () => req<ProjectInvitation[]>("/invitations"),
        invite: (userId: string, role: ProjectRole) =>
            req<ProjectInvitation>("/invitations", { body: { user_id: userId, role } }),
        withdrawInvitation: (id: string) => req<void>(`/invitations/${enc(id)}`, { method: "DELETE" }),
        files: () => req<EditorFile[]>("/files"),
        createFile: (path: string, kind: "text" | "folder", content?: string) =>
            req<EditorFile>("/files", { body: { path, kind, content } }),
        upload: (file: File, path: string) => {
            const form = new FormData();
            form.append("file", file);
            form.append("path", path);
            return req<UploadResult>("/files/upload", { body: form });
        },
        moveFile: (fileId: string, path: string) =>
            req<EditorFile>(`/files/${enc(fileId)}`, { method: "PATCH", body: { path } }),
        deleteFile: (fileId: string) => req<void>(`/files/${enc(fileId)}`, { method: "DELETE" }),
        rawUrl: (fileId: string, version?: string) =>
            directUrl(`${base}/files/${enc(fileId)}/raw`, auth, version ? { v: version } : {}),
        zipUrl: () => directUrl(`${base}/download.zip`, auth),
        eventsUrl: () => directUrl(`${base}/events`, auth),
        shareLinks: () => req<ShareLink[]>("/share-links"),
        createShareLink: (role: ShareRole, label: string, expiresDays?: number | null) =>
            req<ShareLink>("/share-links", { body: { role, label, expires_days: expiresDays ?? undefined } }),
        revokeShareLink: (linkId: string) => req<void>(`/share-links/${enc(linkId)}`, { method: "DELETE" }),
        renewShareLink: (linkId: string) => req<ShareLink>(`/share-links/${enc(linkId)}/renew`, { method: "POST" }),
    };
}

/** Agent tokens of the project: they see only this project. */
function tokenRoutes(base: string, auth: ShareAuth | null) {
    const req = <T>(path: string, opts = {}) => writingRequest<T>(base + path, opts, auth);
    return {
        tokens: () => req<ProjectToken[]>("/tokens"),
        createToken: (body: { name: string; scopes: TokenScope[]; expires_days?: number | null }) =>
            req<{ token: ProjectToken; secret: string }>("/tokens", { body }),
        revokeToken: (tokenId: string) => req<void>(`/tokens/${enc(tokenId)}`, { method: "DELETE" }),
        tokenCalls: (tokenId: string) => req<AuditRow[]>(`/tokens/${enc(tokenId)}/calls`),
        /** Lifetime excerpt budgets of the project's confidential papers (owner only, ADR 3 §8). */
        excerptBudgets: () => req<{ share: number; usage: ExcerptBudgetUse[] }>("/excerpt-budgets"),
        resetExcerptBudget: (userId: string, paperId: string) =>
            req<{ used_before: number }>("/excerpt-budgets/reset", { body: { user_id: userId, paper_id: paperId } }),
    };
}

/** Compile, builds, artifacts and word count. */
function buildRoutes(base: string, auth: ShareAuth | null) {
    const req = <T>(path: string, opts = {}) => writingRequest<T>(base + path, opts, auth);
    const artifact = (n: number | "latest", name: string) => directUrl(`${base}/builds/${n}/${name}`, auth);
    return {
        /** `main`: a compile target (root document); default the project's main file. */
        compile: (main?: string) => req<Build>("/compile", { body: main ? { main_path: main } : {} }),
        builds: (limit = 20, main?: string) => req<Build[]>("/builds", { query: { limit, main } }),
        compileTargets: () => req<CompileTarget[]>("/compile-targets"),
        build: (n: number | "latest") => req<Build>(`/builds/${n}`),
        /** How the newest PDF of the target cites each paper (lib/citeLabels.ts). */
        citeLabels: (main?: string) => req<CiteLabels>("/cite-labels", { query: { main } }),
        pdfUrl: (n: number | "latest") => artifact(n, "output.pdf"),
        synctexUrl: (n: number | "latest") => artifact(n, "output.synctex.gz"),
        /** Exact PDF positions from the build's position build (lib/positions). */
        positionsUrl: (n: number) => artifact(n, "positions"),
        logUrl: (n: number | "latest") => artifact(n, "log"),
        log: async (n: number | "latest") => {
            const res = await fetch(artifact(n, "log"), { credentials: "include" });
            if (!res.ok) throw new Error(res.statusText || `HTTP ${res.status}`);
            return res.text();
        },
        /** The PDF as if every pending suggestion were accepted (members only; lib/suggestionPreview.ts). */
        suggestionPreview: (main?: string) => req<SuggestionPreview>("/suggestion-preview", { body: main ? { main_path: main } : {} }),
        suggestionPreviewUrl: (id: string, name: "output.pdf" | "output.synctex.gz" | "positions") =>
            directUrl(`${base}/suggestion-preview/${enc(id)}/${name}`, auth),
        wordcount: (main?: string) => req<WordCount>("/wordcount", { query: { main } }),
    };
}

/** Git info, history, diffs, restore and named versions. */
function historyRoutes(base: string, auth: ShareAuth | null) {
    const req = <T>(path: string, opts = {}) => writingRequest<T>(base + path, opts, auth);
    return {
        git: () => req<GitInfo>("/git"),
        history: (limit = 50, skip = 0) => req<Commit[]>("/history", { query: { limit, skip } }),
        diff: (sha: string, path?: string) => req<CommitDiff>(`/history/${enc(sha)}/diff`, { query: { path } }),
        fileAtUrl: (sha: string, path: string) => directUrl(`${base}/history/${enc(sha)}/files/${encodePath(path)}`, auth),
        restore: (sha: string, paths?: string[]) =>
            req<unknown>(`/history/${enc(sha)}/restore`, { body: paths?.length ? { paths } : {} }),
        versions: () => req<ProjectVersion[]>("/versions"),
        createVersion: (label: string) => req<ProjectVersion>("/versions", { body: { label } }),
    };
}

/** Every per-project route, bound to one project and (for guests) one share token. */
export function projectApi(projectId: string, auth: ShareAuth | null = null) {
    const base = `/projects/${enc(projectId)}`;
    return { ...projectRoutes(base, auth), ...buildRoutes(base, auth), ...historyRoutes(base, auth), ...tokenRoutes(base, auth) };
}

export type ProjectApi = ReturnType<typeof projectApi>;
