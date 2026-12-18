/**
 * The mobile shell's navigation model (ADR 7 §1): inside a project a bottom tab bar PDF · Review ·
 * Literature · Chat · More instead of the rail, on the same routes as the desktop shell. Every project
 * route shows one screen; its tab is the one the bar marks. More holds the rest (Sources, Verify
 * claims, Files, Git & history, Share & members, the settings).
 *
 * A project opens on the PDF tab (`/p/:id` itself; without a manuscript: Literature). Links made for
 * the desktop land on the same thing shown the mobile way: a notification's `files?thread=…` opens the
 * PDF tab with the thread's sheet, the search (an editor tool) the PDF tab.
 */
import type { Component } from "vue";
import type { LocationQuery, RouteLocationRaw } from "vue-router";
import { BotMessageSquare, Ellipsis, FileText, LibraryBig, MessageSquareText } from "@lucide/vue";
import { visibleSections, type SectionId } from "@/components/layout/nav";

export type MobileTab = "pdf" | "review" | "literature" | "chat" | "more";

export interface TabDef {
    id: MobileTab;
    icon: Component;
    /** i18n key of its name (aria-label and long-press hint; never shown as text). */
    label: string;
    /** Needs the manuscript (no PDF or review without one). */
    manuscript: boolean;
    /** Also for guests of a share link. */
    guest: boolean;
}

export const TABS: readonly TabDef[] = [
    { id: "pdf", icon: FileText, label: "mobile.tabs.pdf", manuscript: true, guest: true },
    { id: "review", icon: MessageSquareText, label: "mobile.tabs.review", manuscript: true, guest: true },
    { id: "literature", icon: LibraryBig, label: "shell.project.related", manuscript: false, guest: true },
    { id: "chat", icon: BotMessageSquare, label: "shell.project.chat", manuscript: false, guest: false },
    { id: "more", icon: Ellipsis, label: "mobile.tabs.more", manuscript: false, guest: true },
];

export interface Viewer {
    guest: boolean;
    manuscript: boolean;
}

export function visibleTabs(v: Viewer): TabDef[] {
    return TABS.filter((t) => (!v.guest || t.guest) && (v.manuscript || !t.manuscript));
}

/** What a project route shows on a phone. `home` is the project itself (the PDF tab). */
export type MobileScreen =
    | "home" | "review" | "related" | "paper" | "chat" | "report" | "sources" | "source" | "verify" | "files" | "history" | "share" | "search";

const SCREENS: readonly MobileScreen[] = ["review", "related", "paper", "chat", "report", "sources", "source", "verify", "files", "history", "share", "search"];

/** The screen of a project route name (`project`, `project-chat`, `shared-paper`, …). */
export function screenOf(name: unknown): MobileScreen {
    const rest = String(name ?? "").replace(/^(project|shared)-?/, "");
    return (SCREENS as readonly string[]).includes(rest) ? (rest as MobileScreen) : "home";
}

const TAB_OF: Record<MobileScreen, MobileTab> = {
    home: "pdf", review: "review", related: "literature", paper: "literature", chat: "chat", report: "chat",
    sources: "more", source: "more", verify: "more", files: "more", history: "more", share: "more", search: "pdf",
};

/** The tab the bar marks for a screen (the screens under More mark More). */
export function tabOf(screen: MobileScreen): MobileTab {
    return TAB_OF[screen];
}

/** The section a screen belongs to (for who may see it), if any. */
const SECTION_OF: Partial<Record<MobileScreen, SectionId>> = {
    related: "related", paper: "related", chat: "chat", report: "chat", sources: "sources", source: "sources",
    verify: "verify", files: "files", history: "history", share: "share",
};
const DEEP_LINKS = ["thread", "suggestion", "claim"];

/**
 * Where a phone goes instead of `screen` (null: it stays): the project's own screen without a
 * manuscript is Literature; a review deep link or the search lands on the PDF tab; a section this
 * viewer does not have goes to the project's first screen.
 */
export function mobileRedirect(screen: MobileScreen, query: LocationQuery, v: Viewer): MobileScreen | null {
    const home: MobileScreen = v.manuscript ? "home" : "related";
    if ((screen === "home" || screen === "review") && !v.manuscript) return "related";
    if (screen === "search") return home;
    if (screen === "files" && DEEP_LINKS.some((k) => typeof query[k] === "string")) return home;
    const section = SECTION_OF[screen];
    if (section && !visibleSections(v).some((s) => s.id === section)) return home;
    return null;
}

/** A link to a screen of the project (members by id, guests by their share token). */
export function screenRoute(screen: MobileScreen, base: { projectId: string } | { token: string }, query: LocationQuery = {}): RouteLocationRaw {
    const prefix = "token" in base ? "shared" : "project";
    return { name: screen === "home" ? prefix : `${prefix}-${screen}`, params: base, query };
}
