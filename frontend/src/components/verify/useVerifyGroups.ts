/**
 * Validation groups in the Verify mode (ADR 2 §11, docs/guide/verifying-claims.md#validation-groups):
 * "group by group" (header rows, remembered per browser) with folding, the selection of several
 * claims (Ctrl/⌘- and Shift-click), moving the selected claims — or the current one — to a group
 * (key G), and which group the sign-off dialog shows. "Group by group" also orders the queue: walking
 * and the position follow the rows on screen, and the items of folded groups are skipped.
 */
import { computed, ref, shallowRef, watch } from "vue";
import { useStorage } from "@vueuse/core";
import { groupedRows, groupOrder, headerId, sectionOf } from "@/lib/annotations/groups";
import type { ValidationGroup, VerifyItem } from "@/lib/annotations/types";
import { STORAGE_KEYS } from "@/lib/storageKeys";
import type { useVerifyQueue } from "./useVerifyQueue";
import type { useValidationGroups } from "./groups/useValidationGroups";

export function useVerifyGroups(q: ReturnType<typeof useVerifyQueue>, vg: ReturnType<typeof useValidationGroups>) {
    const byGroup = useStorage<boolean>(STORAGE_KEYS.verifyByGroup, false);
    const collapsed = shallowRef<ReadonlySet<string>>(new Set());
    const selected = shallowRef<ReadonlySet<string>>(new Set());
    const assigning = ref(false);
    const managing = ref(false);
    const signing = ref<string | null>(null);
    let anchor: string | null = null;

    const known = computed(() => new Set(vg.store.groups.map((g) => g.id)));
    const sectionId = (item: VerifyItem) => headerId(sectionOf(item, known.value));
    q.arrange.value = {
        order: (list) => (byGroup.value ? groupOrder(list, vg.store.groups, q.scope.value) : list),
        hidden: (item) => byGroup.value && collapsed.value.has(sectionId(item)),
    };
    const rows = computed(() => (byGroup.value ? groupedRows(q.items.value, vg.store.groups, collapsed.value, q.scope.value) : null));
    const groupName = (id: string | null | undefined) => vg.store.byId(id)?.name ?? null;
    const currentClaim = computed(() => (q.current.value?.type === "claim" ? q.current.value : null));
    const currentGroup = computed(() => vg.store.byId(currentClaim.value?.group_id));
    const signingGroup = computed<ValidationGroup | null>(() => vg.store.byId(signing.value));
    /** The claims G moves: the selection, else the current claim. */
    const targets = computed(() => {
        const claims = new Set(q.items.value.filter((i) => i.type === "claim").map((i) => i.id));
        const picked = [...selected.value].filter((id) => claims.has(id));
        return picked.length ? picked : currentClaim.value ? [currentClaim.value.id] : [];
    });

    function toggleGroup(id: string): void {
        const next = new Set(collapsed.value);
        if (!next.delete(id)) next.add(id);
        collapsed.value = next;
    }

    /** A click on a row: go there (`one`), or add it to / remove it from the selection, or select a range. */
    function select(id: string, mode: "one" | "toggle" | "range"): void {
        const ids = q.items.value.map((i) => i.id);
        const next = new Set(mode === "one" ? [] : selected.value);
        if (mode === "toggle") {
            if (!next.size && q.current.value) next.add(q.current.value.id);
            if (!next.delete(id)) next.add(id);
        } else if (mode === "range") {
            const [a, b] = [ids.indexOf(anchor ?? q.current.value?.id ?? id), ids.indexOf(id)].sort((x, y) => x - y);
            ids.slice(Math.max(0, a), b + 1).forEach((x) => next.add(x));
        }
        if (mode !== "range") anchor = id;
        selected.value = next;
        q.go(q.items.value.findIndex((i) => i.id === id) - q.index.value);
    }

    const clearSelection = () => (selected.value = new Set());

    async function assign(groupId: string | null): Promise<void> {
        if (!targets.value.length) return;
        await vg.assign(targets.value, groupId);
        clearSelection();
    }

    async function createAndAssign(name: string): Promise<void> {
        if (await vg.createAndAssign(name, targets.value)) clearSelection();
    }

    /** The current item inside a folded group (opened from elsewhere): unfold it, so its row can be seen. */
    watch(() => q.current.value, (c) => {
        const id = c && sectionId(c);
        if (id && byGroup.value && collapsed.value.has(id)) toggleGroup(id);
    });

    return {
        byGroup, collapsed, selected, assigning, managing, signing, rows, groupName, currentClaim, currentGroup, signingGroup, targets,
        toggleGroup, select, clearSelection, assign, createAndAssign,
    };
}
