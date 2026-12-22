/**
 * Navigation model of the two rails.
 *
 * - Outside a project the app rail (AppRail) lists the global areas: Projects, Admin.
 * - Inside a project the project rail (ProjectRail) is the project's activity bar: Files (+ outline),
 *   Search & replace, Review, Related work, Claims, Chat, Git & history, Share & members, Sources. A section may have
 *   a side panel (`panel`) and either keeps the manuscript in the main area or brings its own main view
 *   (`view`): Related work and Sources have both, their list beside their view / reader.
 * - Settings are dialogs, not areas or sections (decision 2026-12-11): the gears at the foot of the
 *   rails open the global settings (`SETTINGS_ENTRY`) and the project settings (`PROJECT_SETTINGS_ENTRY`).
 */
import type { Component } from "vue";
import {
    BotMessageSquare, Files, FolderKanban, GitBranch, LibraryBig, ListChecks, MessagesSquare, Paperclip, Search, Settings, Settings2, Share2, ShieldUser,
} from "@lucide/vue";

/**
 * Rail geometry, shared by both rails (2026-12-11, VS Code's / mdeo-cloud's proportions): a 48 px
 * rail with 4 px padding, every item — top and bottom, the logo and the account included — a 40 px
 * square with its icon centred. The focus ring lies inside the square: the item list scrolls, so it
 * cuts off whatever reaches past its edge.
 */
export const RAIL_NAV = "flex h-full w-12 shrink-0 flex-col items-stretch gap-1 bg-desk px-1 pt-[var(--shell-top)] pb-1";
export const RAIL_BUTTON = "mx-auto size-10 shrink-0";
export const RAIL_FOCUS = "outline-none focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:ring-inset";
export const RAIL_LIST = "scrollbar-none flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto";
export const RAIL_FOOT = "flex flex-col items-center gap-1";

export type AreaId = "projects" | "admin";

export interface Area {
    id: AreaId;
    /** Route name of the area's landing page. */
    route: string;
    icon: Component;
    /** Name: page header, rail tooltip, tab title. */
    label: string;
    /** Path prefixes the area owns (`/` matches only `/` itself). */
    prefixes: string[];
}

export const PROJECTS_AREA: Area = {
    id: "projects", route: "projects", icon: FolderKanban, label: "shell.nav.projects", prefixes: ["/"],
};
export const ADMIN_AREA: Area = {
    id: "admin", route: "admin-users", icon: ShieldUser, label: "shell.nav.admin", prefixes: ["/admin"],
};

const AREAS = [PROJECTS_AREA, ADMIN_AREA];

/** A gear at the foot of a rail that opens a settings dialog. */
export interface DialogEntry {
    icon: Component;
    label: string;
}
export const SETTINGS_ENTRY: DialogEntry = { icon: Settings, label: "shell.nav.settings" };
export const PROJECT_SETTINGS_ENTRY: DialogEntry = { icon: Settings2, label: "shell.project.settings" };

/** Whether `path` lies in the area: exact `/`, otherwise the prefix as a whole path segment. */
export function inArea(area: Area, path: string): boolean {
    return area.prefixes.some((p) => (p === "/" ? path === "/" : path === p || path.startsWith(`${p}/`)));
}

/** The global area a path belongs to, if any (project pages belong to their project, not to an area). */
export function areaOf(path: string): Area | null {
    return AREAS.find((a) => inArea(a, path)) ?? null;
}

// ---- Project sections --------------------------------------------------------------------------

export type SectionId = "files" | "search" | "review" | "related" | "sources" | "verify" | "chat" | "history" | "share";

export interface Section {
    id: SectionId;
    icon: Component;
    label: string;
    /** Has a side panel (collapsed by clicking the active rail item). */
    panel: boolean;
    /** Brings its own main view (child route) instead of the manuscript. */
    view: boolean;
    /** Only in projects with a manuscript. */
    manuscript: boolean;
    /** Also for guests of a share link. */
    guest: boolean;
}

/** The activity bar, top to bottom. */
export const SECTIONS: Section[] = [
    { id: "files", icon: Files, label: "shell.project.files", panel: true, view: false, manuscript: true, guest: true },
    { id: "search", icon: Search, label: "shell.project.search", panel: true, view: false, manuscript: true, guest: true },
    // Comments, claims and suggestions as a list beside the editor and the PDF (ADR 11); its rail item
    // carries a count of what needs someone (ReviewBadge).
    { id: "review", icon: MessagesSquare, label: "shell.project.review", panel: true, view: false, manuscript: true, guest: true },
    { id: "related", icon: LibraryBig, label: "shell.project.related", panel: true, view: true, manuscript: false, guest: true },
    // The Claims area (docs/guide/verifying-claims.md): every sentence ↔ evidence link, one by one;
    // guests read it (no review, edit or check actions).
    { id: "verify", icon: ListChecks, label: "shell.project.verify", panel: false, view: true, manuscript: true, guest: true },
    { id: "chat", icon: BotMessageSquare, label: "shell.project.chat", panel: false, view: true, manuscript: false, guest: false },
    { id: "history", icon: GitBranch, label: "shell.project.history", panel: true, view: false, manuscript: true, guest: false },
    { id: "share", icon: Share2, label: "shell.project.share", panel: true, view: false, manuscript: false, guest: false },
    // Project sources (ADR 2 §11): code, notes, … as claim evidence; guests see the open ones read-only.
    // Last: agents manage them, people meet them where a claim cites one.
    { id: "sources", icon: Paperclip, label: "shell.project.sources", panel: true, view: true, manuscript: false, guest: true },
];
export function sectionById(id: SectionId): Section {
    return SECTIONS.find((s) => s.id === id)!;
}

/** The sections a viewer gets: guests a reduced set, related-work-only projects no manuscript tools. */
export function visibleSections(opts: { guest: boolean; manuscript: boolean }): Section[] {
    return SECTIONS.filter((s) => (!opts.guest || s.guest) && (opts.manuscript || !s.manuscript));
}

/** The section a project opens with: the files when there is a manuscript, else related work. */
export function defaultSection(manuscript: boolean): SectionId {
    return manuscript ? "files" : "related";
}
