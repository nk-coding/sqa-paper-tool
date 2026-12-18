<script setup lang="ts">
/** One project in the list (a row of `useRowListKeys`): title, the user's tag pills, badges (among them
 *  "archives in N days" within two weeks of automatic archiving), owner, last change, and the row menu.
 *  On a phone (ADR 7 §3) two lines — title, then tags, role and date — with the unread count, and a
 *  long press opens the row menu too. */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import ProjectRowMenu from "@/components/editor/shell/ProjectRowMenu.vue";
import { archivesInDays } from "@/lib/autoArchive";
import { formatShortDate } from "@/lib/format";
import type { ProjectTag } from "@/lib/projectTags";
import type { ProjectSummary } from "@/lib/writing/types";
import { useLongPress } from "@/lib/longPress";
import { useViewport } from "@/lib/viewport";
import { useNotificationsStore } from "@/stores/notifications";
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
const { phone } = useViewport();
const notifications = useNotificationsStore();
const unread = computed(() => notifications.items.filter((n) => !n.read_at && n.project.id === props.project.id).length);
const row = ref<HTMLElement | null>(null);
const menu = ref<InstanceType<typeof ProjectRowMenu> | null>(null);
useLongPress(computed(() => (phone.value ? row.value : null)), () => menu.value?.open());
</script>

<template>
    <li ref="row" class="row-focus flex items-stretch pr-2 hover:bg-accent/60" :class="project.archived ? 'opacity-60' : ''" data-row :data-project="project.title">
        <RouterLink v-if="phone" :to="{ name: 'project', params: { projectId: project.id } }" class="min-w-0 flex-1 py-2 pr-2 pl-3" data-row-main>
            <span class="block truncate text-[15px] font-medium">{{ project.title }}</span>
            <span class="mt-0.5 flex min-w-0 items-center gap-1.5 overflow-hidden text-xs text-muted-foreground">
                <TagPill v-for="tag in project.tags ?? []" :key="tag.id" :tag="tag" />
                <span v-if="project.archived" :class="PILL">{{ t("editor.projects.archived") }}</span>
                <span class="shrink-0">{{ t(`editor.role.${project.role}`) }}</span>
                <span class="shrink-0 tabular-nums">· {{ formatShortDate(project.updated_at, locale) }}</span>
            </span>
        </RouterLink>
        <RouterLink v-else :to="{ name: 'project', params: { projectId: project.id } }" class="flex min-w-0 flex-1 items-center gap-3 py-2 pr-3 pl-3" data-row-main>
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
        <span v-if="phone && unread" class="my-auto shrink-0 rounded-full bg-primary px-2 py-0.5 text-[11px] font-medium text-primary-foreground tabular-nums" :aria-label="t('mobile.projects.unread', { n: unread }, unread)" data-project-unread>{{ unread }}</span>
        <ProjectRowMenu ref="menu" class="my-auto" :project="project" :tags="tags" @act="emit('act', $event)" @tagged="emit('tagged', $event)" @tag-created="emit('tagCreated')" />
    </li>
</template>
