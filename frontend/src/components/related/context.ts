/**
 * What the related-work views need from the surrounding project shell
 * (components/layout/projectShell.ts): the project id, the guest's share auth,
 * whether the viewer may edit, links inside the project, the editor to
 * insert a `\cite{…}` into, and opening a file there at a line. Outside a shell (tests, a stray mount) it falls
 * back to the `:projectId` route param, read-only.
 */
import { computed, type ComputedRef } from "vue";
import { useRoute, useRouter, type RouteLocationRaw } from "vue-router";
import { useProjectShell, type ShellTarget } from "@/components/layout/projectShell";
import { insertAtCursor } from "@/components/editor/monaco/edit";
import { relatedApi, type RelatedApi } from "@/lib/relatedApi";

export interface RelatedContext {
    projectId: ComputedRef<string | null>;
    api: ComputedRef<RelatedApi | null>;
    canEdit: ComputedRef<boolean>;
    guest: boolean;
    shareToken: string | null;
    /** The project has a manuscript (a `\cite` has somewhere to go). */
    manuscript: ComputedRef<boolean>;
    to(target: ShellTarget, params?: Record<string, string>, query?: Record<string, string>): RouteLocationRaw;
    /** Insert `text` at the cursor of the open editor; false when no editor is open. */
    insertIntoEditor(text: string): boolean;
    /** Open a project file in the editor (the Files area) at `line`. */
    openFile(path: string, line?: number): Promise<void>;
}

export function useRelated(): RelatedContext {
    const shell = useProjectShell();
    const route = useRoute();
    const router = useRouter();
    const projectId = computed<string | null>(() =>
        shell?.projectId.value ?? (typeof route.params.projectId === "string" ? route.params.projectId : null));
    const shareToken = shell?.shareToken ?? null;
    const api = computed(() =>
        projectId.value ? relatedApi(projectId.value, shareToken ? { shareToken, guestName: shell?.guestName.value } : null) : null);

    function to(target: ShellTarget, params: Record<string, string> = {}, query: Record<string, string> = {}): RouteLocationRaw {
        if (shell) return shell.to(target, params, query);
        const sub = target === "paper" ? `related/${params.paperId}` : target === "report" ? `reports/${params.reportId}`
            : target === "chat" && params.chatId ? `chat/${params.chatId}` : target;
        return { path: `/p/${projectId.value}/${sub}`, query };
    }

    function insertIntoEditor(text: string): boolean {
        const editor = shell?.session.value?.ctx.getEditor() ?? null;
        if (!editor || !shell?.canEdit.value) return false;
        return insertAtCursor(editor, text, "related.cite");
    }

    async function openFile(path: string, line?: number): Promise<void> {
        await router.push(to("files"));
        shell?.session.value?.ctx.openPath(path, line ? { line } : undefined);
    }

    return {
        projectId,
        api,
        canEdit: computed(() => shell?.canEdit.value ?? false),
        guest: shell?.guest ?? false,
        shareToken,
        manuscript: computed(() => shell?.manuscript.value ?? false),
        to,
        insertIntoEditor,
        openFile,
    };
}
