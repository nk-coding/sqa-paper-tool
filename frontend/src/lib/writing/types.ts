/**
 * Shapes of the writing-project routes of streams A (projects, files, share links),
 * C (builds) and D (git history). The editor-wide
 * shapes (EditorFile, Build, Diagnostic) live in components/editor/context.ts.
 */
import type { EditorFile, ProjectRole } from "@/components/editor/context";
import type { ProjectTag } from "@/lib/projectTags";
import type { TokenScope } from "@/types";

export type { Build, Diagnostic, EditorFile, ProjectEvent, ProjectRole } from "@/components/editor/context";

export type Engine = "pdflatex" | "xelatex" | "lualatex";
export const ENGINES: Engine[] = ["pdflatex", "xelatex", "lualatex"];

export interface ProjectSummary {
    id: string;
    slug: string;
    title: string;
    role: ProjectRole;
    owner: { id: string; display_name: string };
    updated_at: string;
    archived: boolean;
    main_path?: string;
    dirty?: boolean;
    /** false = a "related work only" project: no files, compile or PDF until a manuscript is added. */
    manuscript?: boolean;
    /** The requesting user's personal tags (only in the project list; lib/projectTags.ts). */
    tags?: ProjectTag[];
    /** Automatic archiving (lib/autoArchive.ts): days without activity, null = off (the owner sets it). */
    auto_archive_days?: number | null;
    /** When it will be archived unless there is activity; null when off or archived. */
    auto_archive_at?: string | null;
    /** When the worker archived it (cleared by archiving or restoring by hand). */
    auto_archived_at?: string | null;
}

export type SpellLang = "off" | "en" | "de";
export const SPELL_LANGS: SpellLang[] = ["off", "en", "de"];

/** `projects.settings`: shared by everyone in the project; PATCH merges key by key (null removes). */
export interface ProjectSettings {
    /** Compile a little after local edits stop (in every member's browser). */
    auto_compile?: boolean;
    /** Spell check language of the editor (LaTeX stream); absent = off. */
    spell_lang?: SpellLang;
    /** Everyone types with track changes on (docs/develop/track-changes.md). */
    track_changes?: boolean;
    [key: string]: unknown;
}

/** Templates of POST /api/projects (backend projects/templates.py). */
export type ProjectTemplate = "article" | "ieee" | "acm" | "lncs" | "beamer" | "thesis" | "empty";
export const PROJECT_TEMPLATES: ProjectTemplate[] = ["article", "ieee", "acm", "lncs", "beamer", "thesis", "empty"];
/** What a new project starts from: a template, or "related" = related work only (no manuscript). */
export type ProjectStart = ProjectTemplate | "related";

/** The four-eyes rule of verification and sign-off (ADR 3 §5); the owner sets it. */
export const REVIEW_RULES = ["relaxed", "non_author_signoff", "strict"] as const;
export type ReviewRule = (typeof REVIEW_RULES)[number];

export interface Project extends ProjectSummary {
    main_path: string;
    engine: Engine;
    settings: ProjectSettings;
    review_rule?: ReviewRule;
    created_at?: string;
}

export type ProjectPatch = Partial<Pick<Project, "title" | "main_path" | "engine" | "archived" | "auto_archive_days">> & {
    settings?: { [K in keyof ProjectSettings]?: ProjectSettings[K] | null };
    /** `{manuscript: true, template}` adds a manuscript to a related-work-only project. */
    manuscript?: boolean;
    template?: ProjectTemplate;
};

/** One member's lifetime excerpt use of a confidential paper (GET /api/projects/{id}/excerpt-budgets, owner). */
export interface ExcerptBudgetUse {
    user_id: string;
    username: string;
    display_name: string;
    paper_id: string;
    paper_title: string | null;
    paper_ref: string;
    /** Characters of paper text handed to the member's tokens since the last reset. */
    used: number;
    /** 25 % of the paper's text. */
    cap: number;
    last_at: string;
}

/** One flip of the confidential flag (GET /api/projects/{id}/confidentiality-changes, owners only). */
export interface ConfidentialityChange {
    at: string;
    kind: "paper" | "source";
    id: string;
    label: string | null;
    /** The new value: true = marked confidential, false = made open. */
    confidential: boolean;
    by: { id: string; username: string | null; display_name: string | null } | null;
}

/** A project's agent token (GET /api/projects/{id}/tokens; GET /api/tokens adds the project's title). */
export interface ProjectToken {
    id: string;
    project_id: string | null;
    project_title?: string | null;
    name: string;
    prefix: string;
    scopes: TokenScope[];
    created_at: string;
    expires_at: string | null;
    last_used_at: string | null;
    revoked_at: string | null;
}

export interface Member {
    user_id: string;
    username?: string;
    display_name: string;
    role: ProjectRole;
}

/** GET /projects/{id}/invitations (owners): a pending invitation (ADR 3 §11). */
export interface ProjectInvitation {
    id: string;
    user_id: string;
    username: string;
    display_name: string;
    role: ProjectRole;
    invited_by: string;
    created_at: string;
}

/** GET /invitations: the caller's own pending invitations (projects page). */
export interface MyInvitation {
    id: string;
    project: { id: string; title: string; owner: { display_name: string } };
    role: ProjectRole;
    invited_by: string;
    created_at: string;
}

/** GET /projects/{id}/member-candidates (owners): nothing but names. */
export interface MemberCandidate {
    id: string;
    username: string;
    display_name: string;
}

/** One live document connection in the project (`presence` project event). */
export interface PresenceEntry {
    key: string;
    name: string;
    color: string;
    file_id: string | null;
}

/** Share link roles, lowest first (backend `share.LINK_ROLES`): a guest gets that member role's rights. */
export const SHARE_ROLES = ["viewer", "commenter", "editor"] as const;
export type ShareRole = (typeof SHARE_ROLES)[number];
/** Longest (and default) validity of a share link in days (backend `share.LINK_DAYS`, ADR 3 §4). */
export const SHARE_LINK_DAYS = 30;

export interface ShareLink {
    id: string;
    role: ShareRole;
    label: string;
    prefix?: string;
    created_at: string;
    expires_at: string | null;
    revoked_at: string | null;
    last_used_at: string | null;
    /** The member who created the link (null once their account is gone). */
    created_by?: string | null;
    /** In the list: the creator's display name. */
    created_by_name?: string | null;
    /** In the list: whether the caller may renew it (owner; the creator of a view or comment link). */
    renewable?: boolean;
    /** Only in the answer to the POST that created the link (the secret is shown once). */
    token?: string;
    url?: string;
}

export interface ShareResolve {
    project_id: string;
    title: string;
    role: ShareRole;
}

/** A document the project can compile: its main file or another root document (`\documentclass`). */
export interface CompileTarget {
    path: string;
    main: boolean;
}

export interface WordCount {
    words: number;
    headers: number;
    captions: number;
    math_inline: number;
    math_display: number;
    per_file?: Record<string, number> | { path: string; words: number }[];
}

export interface GitInfo {
    clone_url: string;
    clone_url_share_hint?: string | null;
    head: string | null;
    dirty: boolean;
    last_snapshot_at: string | null;
    /** Nobody has written anything yet: a plain push may bring a repository with a history of its own. */
    first_push?: boolean;
    /** The project before each force push, newest first (owners). */
    replaced?: Commit[];
}

/** git name-status letter: A(dded), M(odified), D(eleted), R(enamed), C(opied), T(ype). */
export type ChangeStatus = "A" | "M" | "D" | "R" | "C" | "T" | string;

export interface Commit {
    sha: string;
    message: string;
    authors: string[];
    at: string;
    files: { path: string; status: ChangeStatus }[];
    /** A pushed commit: who pushed it, as the server knows (ADR 3 §9); its `authors` are the pusher's claim. */
    pushed_by?: { name: string; via: "user" | "token" | "share_link" } | null;
    authors_verified?: boolean;
}

export interface CommitDiff {
    files: { path: string; status: ChangeStatus; diff: string }[];
}

export interface ProjectVersion {
    id: string;
    n: number;
    tag: string;
    label: string;
    commit_sha: string;
    created_at: string;
    created_by: { id: string; display_name: string | null } | null;
}

export interface UploadResult {
    files: EditorFile[];
    /** Zip entries that were not imported (unsafe paths, too large, …). */
    skipped: unknown[];
}
