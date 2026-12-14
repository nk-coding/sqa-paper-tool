/**
 * Validation groups in a view (ADR 2; docs/guide/verifying-claims.md#validation-groups): the
 * shared groups store attached for the view's lifetime, who may do what, and the actions with
 * their busy/notice handling (`useAnnotations().run`). Managing groups and assigning claims:
 * signed-in members with the editor role; signing off: the same people (the server also refuses
 * agents); the report: members (never share-link guests).
 */
import { computed, onBeforeUnmount } from "vue";
import { useAnnotations } from "@/components/editor/annotations/useAnnotations";
import { downloadFile } from "@/lib/download";
import { useGroupsStore } from "@/lib/annotations/groupsStore";
import type { ReportFormat, ValidationGroup } from "@/lib/annotations/types";

export type Annotations = ReturnType<typeof useAnnotations>;

const slug = (text: string) => text.replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80).toLowerCase() || "all";

export function useValidationGroups(a: Annotations = useAnnotations()) {
    const store = useGroupsStore();
    onBeforeUnmount(store.attach(a.ctx, a.store.api().groups));
    const person = computed(() => !a.ctx.shareToken);
    const canManage = computed(() => person.value && a.rights.value.edit);
    const canSignOff = computed(() => person.value && a.rights.value.edit);
    const canExport = person;

    const assign = (claimIds: string[], groupId: string | null) =>
        a.run("group", () => store.change((api) => api.assign(claimIds, groupId)));

    async function createAndAssign(name: string, claimIds: string[]): Promise<ValidationGroup | undefined> {
        return a.run("group", async () => {
            const made = await store.api().create(name.trim());
            if (claimIds.length) await store.api().assign(claimIds, made.id);
            await store.reload();
            return made;
        });
    }

    async function exportReport(format: ReportFormat, group: ValidationGroup | null = null): Promise<void> {
        const name = `validation-report-${slug(group?.name ?? "all")}.${format}`;
        await a.run("export", () => downloadFile(store.api().reportUrl(format, group?.id), name));
    }

    return { a, store, canManage, canSignOff, canExport, assign, createAndAssign, exportReport };
}
