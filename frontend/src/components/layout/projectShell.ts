/**
 * The project shell's context (ProjectShellView provides it; contract for the views it hosts:
 * related work, paper reader, chat, reports, the project settings dialog — docs/REORG.md §5).
 *
 * Views inside the shell `inject(PROJECT_SHELL)` (or `useProjectShell()`) for the project id,
 * the guest's share auth, the project row and the role, and build links with `shell.to(...)` so
 * the same component works for members (`/p/:projectId/…`) and share-link guests (`/s/:token/…`).
 */
import { computed, inject, type ComputedRef, type InjectionKey, type Ref } from "vue";
import type { RouteLocationRaw } from "vue-router";
import type { EditorSession } from "@/components/editor/shell/session";
import type { Project, ProjectRole } from "@/lib/writing/types";
import type { SectionId } from "./nav";

/** Route targets inside a project: the sections plus the pages below them. */
export type ShellTarget = SectionId | "paper" | "report" | "source" | "review";

/** Child route names per target (members `project-…`, guests `shared-…`). */
export function shellRouteName(target: ShellTarget, guest: boolean): string {
    return `${guest ? "shared" : "project"}-${target}`;
}

export interface ProjectShell {
    /** The project's id (for guests known once the share link is resolved). */
    projectId: Readonly<Ref<string | null>>;
    /** Share token of a guest (send as X-Share-Token), null for members. */
    shareToken: string | null;
    guestName: Ref<string | null>;
    guest: boolean;
    /** The project row (title, role, manuscript, engine, settings) once loaded. */
    project: Readonly<Ref<Project | null>>;
    role: Readonly<Ref<ProjectRole>>;
    /** role ≥ editor. */
    canEdit: ComputedRef<boolean>;
    /** The project has a manuscript (files, compile, PDF). */
    manuscript: ComputedRef<boolean>;
    /** The live editor session (files, builds, events); null until the project is opened. */
    session: Readonly<Ref<EditorSession | null>>;
    /** A link inside this project, e.g. `to("paper", { paperId })`, `to("chat", { chatId })`. */
    to(target: ShellTarget, params?: Record<string, string>, query?: Record<string, string>): RouteLocationRaw;
    /** The side panel is on screen (the project name then heads it instead of the main bar). */
    sidePanelShown: ComputedRef<boolean>;
    /** The right side panel (chat dock) is on screen (its toggle then sits in the bar above it). */
    rightPanelShown: ComputedRef<boolean>;
    /** Reload the project row (after settings changed it). */
    reload(): Promise<void>;
}

export const PROJECT_SHELL: InjectionKey<ProjectShell> = Symbol("project-shell");

/**
 * The shell context of an open project, for either shell (desktop workbench or mobile shell, ADR 7):
 * the session's project state plus links inside the project. `panels` says which side panels are on
 * screen (the mobile shell has none).
 */
export function createProjectShell(
    s: EditorSession,
    shareToken: string | null,
    panels: { side: ComputedRef<boolean>; right: ComputedRef<boolean> },
): ProjectShell {
    const guest = !!shareToken;
    function to(target: ShellTarget, params: Record<string, string> = {}, query: Record<string, string> = {}): RouteLocationRaw {
        const base = guest ? { token: shareToken! } : { projectId: s.ctx.projectId };
        return { name: shellRouteName(target, guest), params: { ...base, ...params }, query };
    }
    return {
        projectId: computed(() => s.ctx.projectId),
        shareToken,
        guestName: s.ctx.guestName,
        guest,
        project: s.project,
        role: s.ctx.role,
        canEdit: s.ctx.canEdit,
        manuscript: s.manuscript,
        session: computed(() => s),
        to,
        sidePanelShown: panels.side,
        rightPanelShown: panels.right,
        reload: async () => void (await s.loadProject()),
    };
}

/** The surrounding project shell, or null outside a project. */
export function useProjectShell(): ProjectShell | null {
    return inject(PROJECT_SHELL, null);
}
