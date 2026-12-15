<script setup lang="ts">
/**
 * `/`: the projects the user is a member of — the unit of everything (docs/REORG.md): rows, create
 * (from a template or "related work only"), copy, archive, delete; pending invitations above them
 * (ADR 3 §11).
 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, useRouter } from "vue-router";
import { Plus } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import AppHeader from "@/components/layout/AppHeader.vue";
import PageShell from "@/components/layout/PageShell.vue";
import CopyProjectDialog from "@/components/editor/shell/CopyProjectDialog.vue";
import PendingInvitations from "@/components/editor/shell/PendingInvitations.vue";
import ProjectRowMenu from "@/components/editor/shell/ProjectRowMenu.vue";
import TemplatePicker from "@/components/editor/shell/TemplatePicker.vue";
import { errorText } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import { useRowListKeys } from "@/lib/rowList";
import { projectsApi } from "@/lib/writing/api";
import type { ProjectStart, ProjectSummary } from "@/lib/writing/types";

const { t, locale } = useI18n();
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

const shown = computed(() => projects.value.filter((p) => showArchived.value || !p.archived));
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

async function load() {
    try {
        projects.value = await projectsApi.list();
    } catch (err) {
        error.value = errorText(err);
    } finally {
        loaded.value = true;
    }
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
        if (action === "delete") await projectsApi.remove(p.id);
        else await projectsApi.update(p.id, { archived: action === "archive" });
        await load();
    } catch (err) {
        error.value = errorText(err);
    }
}

onMounted(load);
</script>

<template>
    <PageShell>
        <template #header>
            <AppHeader>
                <template #actions>
                    <label class="flex items-center gap-1.5 text-xs text-muted-foreground">
                        {{ t("editor.projects.showArchived") }}
                        <Switch v-model="showArchived" />
                    </label>
                    <Button size="sm" class="h-7 text-xs" @click="(title = ''), (template = 'article'), (createOpen = true)"><Plus />{{ t("editor.projects.create") }}</Button>
                </template>
            </AppHeader>
        </template>
        <p v-if="error" class="px-3 py-2 text-xs text-destructive">{{ error }}</p>
        <div class="min-h-0 flex-1 overflow-auto">
            <PendingInvitations @joined="load" />
            <p v-if="loaded && !shown.length" class="p-6 text-center text-sm text-muted-foreground">{{ t("editor.projects.empty") }}</p>
            <ul ref="list" class="divide-y">
                <li v-for="p in shown" :key="p.id" class="row-focus flex items-stretch pr-2 hover:bg-accent/60" :class="p.archived ? 'opacity-60' : ''" data-row>
                    <RouterLink :to="{ name: 'project', params: { projectId: p.id } }" class="flex min-w-0 flex-1 items-center gap-3 py-2 pr-3 pl-3" data-row-main>
                        <span class="min-w-0 flex-1 truncate text-sm font-medium">{{ p.title }}</span>
                        <span v-if="p.manuscript === false" class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{{ t("editor.projects.relatedOnly") }}</span>
                        <span v-if="p.archived" class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{{ t("editor.projects.archived") }}</span>
                        <span class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{{ t(`editor.role.${p.role}`) }}</span>
                        <span class="w-36 truncate text-xs text-muted-foreground">{{ p.owner.display_name }}</span>
                        <span class="w-28 text-right text-xs text-muted-foreground tabular-nums">{{ formatShortDate(p.updated_at, locale) }}</span>
                    </RouterLink>
                    <ProjectRowMenu class="self-center" :project="p" @act="act(p, $event)" />
                </li>
            </ul>
        </div>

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
                        <Button type="button" variant="outline" @click="createOpen = false">{{ t("shell.common.cancel") }}</Button>
                        <Button type="submit" :disabled="!title.trim()">{{ t("shell.common.create") }}</Button>
                    </DialogFooter>
                </form>
            </DialogContent>
        </Dialog>
        <CopyProjectDialog v-if="copying" v-model:open="copyOpen" :project-id="copying.id" :title="copying.title" />
    </PageShell>
</template>
