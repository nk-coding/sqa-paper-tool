<script setup lang="ts">
/**
 * `/`: the projects the user is a member of — the unit of everything: rows, create
 * (from a template or "related work only"), copy, archive, delete; pending invitations above them
 * (ADR 3 §11); import a project archive or a LaTeX ZIP as a new project (ADR 8: the header's import action, and in
 * the create dialog, which is how a phone reaches it). The user's personal tags (docs/develop/data-model.md) filter the rows (every selected
 * tag) and can group them (a project under each of its tags, untagged last, groups collapsible).
 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { ChevronDown, ChevronRight, Plus, Upload } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import AppHeader from "@/components/layout/AppHeader.vue";
import { BarAction } from "@/components/layout/bar";
import PageShell from "@/components/layout/PageShell.vue";
import CopyProjectDialog from "@/components/editor/shell/CopyProjectDialog.vue";
import PendingInvitations from "@/components/editor/shell/PendingInvitations.vue";
import TemplatePicker from "@/components/editor/shell/TemplatePicker.vue";
import ImportProjectDialog from "@/components/projects/ImportProjectDialog.vue";
import FileDrop from "@/components/common/FileDrop.vue";
import { isProjectZip } from "@/components/projects/archiveFile";
import ManageTagsDialog from "@/components/projects/ManageTagsDialog.vue";
import ProjectRow from "@/components/projects/ProjectRow.vue";
import TagFilterBar from "@/components/projects/TagFilterBar.vue";
import TagPill from "@/components/projects/TagPill.vue";
import MobileProjectsHeader from "@/components/mobile/projects/MobileProjectsHeader.vue";
import { useViewport } from "@/lib/viewport";
import { useTagView } from "@/components/projects/tagView";
import { errorText } from "@/lib/api";
import { groupByTag, withEveryTag, type ProjectTag, type ProjectTagUse, type TagGroup } from "@/lib/projectTags";
import { useRowListKeys } from "@/lib/rowList";
import { projectsApi, tagsApi } from "@/lib/writing/api";
import type { ProjectStart, ProjectSummary } from "@/lib/writing/types";
import { useAuthStore } from "@/stores/auth";

const { t } = useI18n();
const router = useRouter();
const projects = ref<ProjectSummary[]>([]);
const loaded = ref(false);
const error = ref<string | null>(null);
const showArchived = ref(false);
const createOpen = ref(false);
const title = ref("");
const template = ref<ProjectStart>("article");
const copying = ref<ProjectSummary | null>(null);
const copyOpen = ref(false);
const importOpen = ref(false);
/** A ZIP dropped on the list: the import starts with it. */
const importFile = ref<File | null>(null);
const openImport = () => ((createOpen.value = false), (importFile.value = null), (importOpen.value = true));
function dropped(files: File[]) {
    const file = files.find(isProjectZip);
    if (!file) return;
    createOpen.value = false;
    importFile.value = file;
    importOpen.value = true;
}

const tags = ref<ProjectTagUse[] | null>(null);
const manageOpen = ref(false);
const auth = useAuthStore();
const { view, toggleGroup } = useTagView(() => auth.me?.id, tags);

const { phone } = useViewport();
/** The phone's search field (ADR 7 §3): title or owner. */
const search = ref("");
const matches = (p: ProjectSummary, needle: string) =>
    !needle || p.title.toLowerCase().includes(needle) || p.owner.display_name.toLowerCase().includes(needle);
const shown = computed(() => {
    const needle = search.value.trim().toLowerCase();
    return withEveryTag(projects.value.filter((p) => (showArchived.value || !p.archived) && matches(p, needle)), view.value.selected);
});
const openCreate = () => ((title.value = ""), (template.value = "article"), (createOpen.value = true));
type Group = TagGroup<ProjectSummary> & { header: boolean; open: boolean };
const groups = computed<Group[]>(() => {
    if (!view.value.grouped) return [{ key: "all", tag: null, projects: shown.value, header: false, open: true }];
    return groupByTag(shown.value, tags.value ?? [])
        .map((g) => ({ ...g, header: true, open: !view.value.collapsed.includes(g.key) }));
});
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

async function loadTags() {
    try {
        tags.value = await tagsApi.list();
    } catch (err) {
        error.value = errorText(err);
    }
}

async function load() {
    try {
        projects.value = await projectsApi.list();
    } catch (err) {
        error.value = errorText(err);
    } finally {
        loaded.value = true;
    }
}

/** A row's tags changed: patch the row in place, recount the tags. */
function tagged(p: ProjectSummary, next: ProjectTag[]) {
    projects.value = projects.value.map((x) => (x.id === p.id ? { ...x, tags: next } : x));
    void loadTags();
}

async function create() {
    try {
        const start = template.value;
        const p = start === "related"
            ? await projectsApi.create(title.value.trim(), "empty", false)
            : await projectsApi.create(title.value.trim(), start);
        createOpen.value = false;
        await router.push({ name: "project", params: { projectId: p.id } });
    } catch (err) {
        error.value = errorText(err);
    }
}

async function act(p: ProjectSummary, action: "archive" | "restore" | "delete" | "copy") {
    error.value = null;
    if (action === "copy") {
        copying.value = p;
        copyOpen.value = true;
        return;
    }
    try {
        if (action === "delete") {
            projects.value = projects.value.filter((x) => x.id !== p.id); // gone at once; a refusal brings it back
            await projectsApi.remove(p.id);
        } else await projectsApi.update(p.id, { archived: action === "archive" });
        await load();
    } catch (err) {
        if (action === "delete") await load();
        error.value = errorText(err);
    }
}

const reloadAll = () => Promise.all([load(), loadTags()]);
onMounted(reloadAll);
</script>

<template>
    <PageShell>
        <template #header>
            <MobileProjectsHeader
                v-if="phone"
                v-model:selected="view.selected"
                v-model:grouped="view.grouped"
                v-model:search="search"
                v-model:archived="showArchived"
                :tags="tags ?? []"
                @create="openCreate"
                @manage="manageOpen = true"
            />
            <AppHeader v-else>
                <template #title>
                    <TagFilterBar v-model:selected="view.selected" v-model:grouped="view.grouped" :tags="tags ?? []" @manage="manageOpen = true" />
                </template>
                <template #actions>
                    <label class="flex items-center gap-1.5 text-xs text-muted-foreground">
                        {{ t("editor.projects.showArchived") }}
                        <Switch v-model="showArchived" />
                    </label>
                    <BarAction :icon="Upload" :label="t('editor.archive.importTitle')" :priority="40" data-import-project @click="openImport" />
                    <Button size="sm" class="h-7 text-xs" @click="openCreate"><Plus />{{ t("editor.projects.create") }}</Button>
                </template>
            </AppHeader>
        </template>
        <p v-if="error" class="px-3 py-2 text-xs text-destructive">{{ error }}</p>
        <FileDrop any-file :label="t('editor.archive.drop')" class="flex min-h-0 flex-1 flex-col" data-projects-drop @files="dropped">
        <div class="min-h-0 flex-1 overflow-auto">
            <PendingInvitations @joined="load" />
            <p v-if="loaded && !shown.length" class="p-6 text-center text-sm text-muted-foreground">
                {{ view.selected.length ? t("editor.projects.tags.noMatch") : t("editor.projects.empty") }}
            </p>
            <ul ref="list" class="divide-y" data-testid="project-list">
                <template v-for="g in groups" :key="g.key">
                    <li v-if="g.header" class="row-focus bg-panel-header" data-row :data-group="g.key">
                        <button type="button" class="flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs font-medium outline-none" :aria-expanded="g.open" data-row-main @click="toggleGroup(g.key)">
                            <component :is="g.open ? ChevronDown : ChevronRight" class="size-3.5 text-muted-foreground" />
                            <TagPill v-if="g.tag" :tag="g.tag" />
                            <span v-else class="text-muted-foreground">{{ t("editor.projects.tags.untagged") }}</span>
                            <span class="text-muted-foreground tabular-nums">{{ g.projects.length }}</span>
                        </button>
                    </li>
                    <template v-if="g.open">
                        <ProjectRow
                            v-for="p in g.projects"
                            :key="`${g.key}:${p.id}`"
                            :project="p"
                            :tags="tags ?? []"
                            @act="act(p, $event)"
                            @tagged="tagged(p, $event)"
                            @tag-created="loadTags"
                        />
                    </template>
                </template>
            </ul>
        </div>
        </FileDrop>

        <Dialog v-model:open="createOpen">
            <DialogContent class="max-h-[90vh] max-w-md overflow-auto">
                <DialogHeader>
                    <DialogTitle>{{ t("editor.projects.create") }}</DialogTitle>
                    <DialogDescription class="sr-only">{{ t("editor.projects.createIntro") }}</DialogDescription>
                </DialogHeader>
                <form class="space-y-3" @submit.prevent="create">
                    <Input v-model="title" :placeholder="t('editor.projects.titlePlaceholder')" autofocus />
                    <div class="space-y-1.5">
                        <p class="text-xs text-muted-foreground">{{ t("editor.projects.templateLabel") }}</p>
                        <TemplatePicker v-model="template" with-related />
                    </div>
                    <DialogFooter>
                        <Button type="button" variant="ghost" class="sm:mr-auto" data-create-import @click="openImport"><Upload />{{ t("editor.archive.importTitle") }}</Button>
                        <Button type="button" variant="outline" @click="createOpen = false">{{ t("shell.common.cancel") }}</Button>
                        <Button type="submit" :disabled="!title.trim()">{{ t("shell.common.create") }}</Button>
                    </DialogFooter>
                </form>
            </DialogContent>
        </Dialog>
        <ImportProjectDialog v-model:open="importOpen" :file="importFile" @imported="load" />
        <ManageTagsDialog v-model:open="manageOpen" :tags="tags ?? []" @changed="reloadAll" />
        <CopyProjectDialog v-if="copying" v-model:open="copyOpen" :project-id="copying.id" :title="copying.title" />
    </PageShell>
</template>
