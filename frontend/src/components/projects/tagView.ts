/**
 * The project list's tag view (filter, grouping, collapsed groups), remembered in this browser per
 * user (lib/projectTags.ts). Ids of tags that are gone are dropped once the tags have loaded.
 */
import { ref, watch, type Ref } from "vue";
import { loadTagView, pruneTagView, saveTagView, type ProjectTag, type TagView } from "@/lib/projectTags";

export function useTagView(userId: () => string | null | undefined, tags: Ref<ProjectTag[] | null>) {
    const view = ref<TagView>({ selected: [], grouped: false, collapsed: [] });
    watch(userId, (id) => {
        if (id) view.value = loadTagView(id);
    }, { immediate: true });
    watch(view, (v) => {
        const id = userId();
        if (id) saveTagView(id, v);
    }, { deep: true });
    watch(tags, (list) => {
        if (list) view.value = pruneTagView(view.value, list);
    });

    function toggleGroup(key: string) {
        const collapsed = view.value.collapsed;
        view.value.collapsed = collapsed.includes(key) ? collapsed.filter((k) => k !== key) : [...collapsed, key];
    }
    return { view, toggleGroup };
}
