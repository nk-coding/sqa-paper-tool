<script setup lang="ts">
/** One project in the list (a row of `useRowListKeys`): title, the user's tag pills, badges (among them
 *  "archives in N days" within two weeks of automatic archiving), owner, last change, and the row menu. */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import ProjectRowMenu from "@/components/editor/shell/ProjectRowMenu.vue";
import { archivesInDays } from "@/lib/autoArchive";
import { formatShortDate } from "@/lib/format";
import type { ProjectTag } from "@/lib/projectTags";
import type { ProjectSummary } from "@/lib/writing/types";
import TagPill from "./TagPill.vue";

const props = defineProps<{ project: ProjectSummary; tags: ProjectTag[] }>();
const emit = defineEmits<{
    act: [action: "archive" | "restore" | "delete" | "copy"];
    tagged: [tags: ProjectTag[]];
    tagCreated: [];
}>();
const { t, locale } = useI18n();
const archivesIn = computed(() => archivesInDays(props.project.auto_archive_at));
const PILL = "shrink-0 rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground";
</script>

<template>
    <li class="row-focus flex items-stretch pr-2 hover:bg-accent/60" :class="project.archived ? 'opacity-60' : ''" data-row :data-project="project.title">
        <RouterLink :to="{ name: 'project', params: { projectId: project.id } }" class="flex min-w-0 flex-1 items-center gap-3 py-2 pr-3 pl-3" data-row-main>
            <span class="min-w-0 flex-1 truncate text-sm font-medium">{{ project.title }}</span>
            <span v-if="project.tags?.length" class="flex min-w-0 shrink items-center gap-1 overflow-hidden">
                <TagPill v-for="tag in project.tags" :key="tag.id" :tag="tag" />
            </span>
            <span v-if="project.manuscript === false" :class="PILL">{{ t("editor.projects.relatedOnly") }}</span>
            <span v-if="archivesIn !== null" :class="PILL" data-archives-in>{{ t("editor.projects.archivesIn", { n: archivesIn }, archivesIn) }}</span>
            <span v-if="project.archived" :class="PILL">{{ t("editor.projects.archived") }}</span>
            <span :class="PILL">{{ t(`editor.role.${project.role}`) }}</span>
            <span class="w-36 truncate text-xs text-muted-foreground">{{ project.owner.display_name }}</span>
            <span class="w-28 text-right text-xs text-muted-foreground tabular-nums">{{ formatShortDate(project.updated_at, locale) }}</span>
        </RouterLink>
        <ProjectRowMenu :project="project" :tags="tags" @act="emit('act', $event)" @tagged="emit('tagged', $event)" @tag-created="emit('tagCreated')" />
    </li>
</template>
