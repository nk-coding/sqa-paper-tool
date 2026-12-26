<script setup lang="ts">
/**
 * Side panel of the rail's Sources section (ADR 2 §11): the project's sources as compact rows (kind
 * icon, name, `v3`, confidential, changed upstream, lost), a filter, and for editors the add menu
 * (Upload file, From project file, New note, Add link) and file drops anywhere on the panel. A row
 * opens the source in the main area (`sources/:key`); ↑/↓ walk the rows (lib/rowList.ts). Share-link
 * guests see the open sources, read-only.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import FileDrop from "@/components/common/FileDrop.vue";
import { BarItem } from "@/components/layout/bar";
import PanelHeader from "@/components/editor/shell/PanelHeader.vue";
import { Input } from "@/components/ui/input";
import { useRowListKeys } from "@/lib/rowList";
import type { SourceBrief } from "@/lib/sources/types";
import AddSourceMenu from "./AddSourceMenu.vue";
import FieldDialog from "./FieldDialog.vue";
import ProjectFileDialog from "./ProjectFileDialog.vue";
import SourceRow from "./SourceRow.vue";
import { useSourceActions } from "./useSourceActions";

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const actions = useSourceActions();
const { ctx, store } = actions;
const q = ref("");
const dialog = ref<"file" | "note" | "link" | null>(null);
const dialogOpen = (which: "file" | "note" | "link") => computed({
    get: () => dialog.value === which,
    set: (on: boolean) => (dialog.value = on ? which : null),
});
const fileOpen = dialogOpen("file");
const noteOpen = dialogOpen("note");
const linkOpen = dialogOpen("link");

const rows = computed(() => {
    const needle = q.value.trim().toLowerCase();
    if (!needle) return store.sources;
    return store.sources.filter((s) => [s.name, s.detail, s.key, s.path, s.url, s.kind].some((x) => x?.toLowerCase().includes(needle)));
});
const activeKey = computed(() => (typeof route.params.sourceKey === "string" ? route.params.sourceKey : null));
const cited = computed(() => store.sources.flatMap((s) => (s.path ? [s.path] : [])));
const count = computed(() => t("sources.count", { n: store.sources.length }, store.sources.length));
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

async function remove(s: SourceBrief) {
    if ((await actions.remove(s)) && activeKey.value === s.key) void router.push(ctx.to(null));
}
</script>

<template>
    <FileDrop :label="t('sources.add.drop')" :disabled="!ctx.canEdit.value" any-file class="flex h-full min-h-0 flex-col" data-sources-panel @files="actions.upload">
        <PanelHeader :title="t('shell.project.sources')">
            <BarItem :priority="10" hideable><span class="mr-1 text-[11px] text-muted-foreground tabular-nums">{{ count }}</span></BarItem>
            <AddSourceMenu
                v-if="ctx.canEdit.value"
                :kinds="store.kinds"
                :files="ctx.manuscript.value"
                :busy="actions.busy.value === 'upload'"
                @files="actions.upload"
                @project-file="dialog = 'file'"
                @note="dialog = 'note'"
                @link="dialog = 'link'"
            />
        </PanelHeader>
        <div class="shrink-0 px-2 pt-2 pb-1.5">
            <Input v-model="q" :placeholder="t('sources.filter')" :aria-label="t('sources.filter')" class="h-7 px-2 text-xs md:text-xs" data-sources-filter />
        </div>
        <p v-if="actions.error.value || store.error" class="px-3 py-1 text-xs text-destructive">{{ actions.error.value || store.error }}</p>
        <div class="min-h-0 flex-1 overflow-auto">
            <p v-if="!store.loading && !store.sources.length" class="px-3 py-2 text-xs text-muted-foreground">
                {{ ctx.canEdit.value ? t("sources.empty") : t("sources.emptyReadOnly") }}
            </p>
            <p v-else-if="store.sources.length && !rows.length" class="px-3 py-2 text-xs text-muted-foreground">{{ t("sources.noMatch") }}</p>
            <ul ref="list" class="divide-y divide-border/60" data-sources-list>
                <li v-for="s in rows" :key="s.id">
                    <SourceRow
                        :source="s"
                        :to="ctx.to(s.key)"
                        :can-edit="ctx.canEdit.value"
                        :active="activeKey === s.key"
                        :busy="actions.busy.value === s.key"
                        @confidential="(v) => actions.setConfidential(s, v)"
                        @upload="(f) => actions.newVersion(s, f)"
                        @remove="remove(s)"
                    />
                </li>
            </ul>
        </div>
        <template v-if="ctx.canEdit.value">
            <ProjectFileDialog v-model:open="fileOpen" :cited="cited" :action="actions.addProjectFile" />
            <FieldDialog
                v-model:open="noteOpen"
                :title="t('sources.add.noteTitle')"
                :intro="t('sources.add.noteIntro')"
                :label="t('sources.add.noteName')"
                :submit="t('sources.add.noteCreate')"
                :maxlength="120"
                :action="actions.newNote"
            />
            <FieldDialog
                v-model:open="linkOpen"
                :title="t('sources.add.linkTitle')"
                :intro="t('sources.add.linkIntro')"
                :label="t('sources.add.linkUrl')"
                :submit="t('sources.add.linkAdd')"
                :maxlength="2048"
                :action="actions.addLink"
            />
        </template>
    </FileDrop>
</template>
