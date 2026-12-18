<script setup lang="ts">
/**
 * The body of the "Tags…" popover of a project row: the user's personal tags as checkboxes (ticked =
 * on this project) and a field for a new tag, which goes on the project right away. Every change is
 * saved at once (`PUT /api/me/projects/{id}/tags`); `changed` carries the project's tags afterwards.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Checkbox } from "@/components/ui/checkbox";
import { errorText } from "@/lib/api";
import { TAG_DOT, type ProjectTag } from "@/lib/projectTags";
import { tagsApi } from "@/lib/writing/api";
import NewTagForm from "./NewTagForm.vue";

const props = defineProps<{ projectId: string; on: ProjectTag[]; tags: ProjectTag[] }>();
const emit = defineEmits<{ changed: [tags: ProjectTag[]]; created: [] }>();
const { t } = useI18n();
const busy = ref(false);
const error = ref<string | null>(null);
const onIds = computed(() => new Set(props.on.map((tag) => tag.id)));

async function save(ids: string[]) {
    busy.value = true;
    error.value = null;
    try {
        emit("changed", await tagsApi.setForProject(props.projectId, ids));
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}

function toggle(id: string, checked: boolean) {
    const ids = [...onIds.value].filter((x) => x !== id);
    void save(checked ? [...ids, id] : ids);
}

/** A new tag goes on the project right away. */
async function created(tag: ProjectTag) {
    emit("created");
    await save([...onIds.value, tag.id]);
}
</script>

<template>
    <div class="space-y-2 text-xs" data-testid="project-tags-picker">
        <p class="px-1 font-medium">{{ t("editor.projects.tags.title") }}</p>
        <div v-if="tags.length" class="max-h-56 overflow-y-auto">
            <label v-for="tag in tags" :key="tag.id" class="flex cursor-pointer items-center gap-2 rounded-md px-1 py-1 hover:bg-accent" :data-tag="tag.name">
                <Checkbox :model-value="onIds.has(tag.id)" :disabled="busy" @update:model-value="(v) => toggle(tag.id, v === true)" />
                <span class="size-1.5 shrink-0 rounded-full" :class="TAG_DOT[tag.colour]" aria-hidden="true" />
                <span class="truncate">{{ tag.name }}</span>
            </label>
        </div>
        <p v-else class="px-1 text-muted-foreground">{{ t("editor.projects.tags.none") }}</p>
        <NewTagForm class="border-t pt-2" :tags="tags" :disabled="busy" @created="created" />
        <p v-if="error" class="px-1 text-destructive">{{ error }}</p>
    </div>
</template>
