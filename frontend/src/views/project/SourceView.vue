<script setup lang="ts">
/**
 * One project source in the main area (ADR 2 §11; `sources/:sourceKey?v=&sel=&diff=`): its kind's
 * viewer (components/sources/registry.ts) at the version `v` (default: the head), the selection `sel`
 * marked, or two versions compared (`diff`). Above the viewer the spans claims cite, and a selection's
 * address: drag it into the editor or onto a claim card, copy it, or *Link to claim…*. Editors write a
 * note on its head (saved debounced) and flip the confidential flag; guests read open sources, and of a
 * confidential one only what it is (ADR 10: its content stays inside).
 */
import { BarItem } from "@/components/layout/bar";
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import ShowListButton from "@/components/related/ShowListButton.vue";
import WorkbenchBar from "@/components/editor/shell/WorkbenchBar.vue";
import MetaParts from "@/components/related/MetaParts.vue";
import CitedSpans from "@/components/sources/CitedSpans.vue";
import SourceName from "@/components/sources/SourceName.vue";
import SourcePills from "@/components/sources/SourcePills.vue";
import SourceSelectionBar from "@/components/sources/SourceSelectionBar.vue";
import SourceStage from "@/components/sources/SourceStage.vue";
import SourceVersionBar from "@/components/sources/SourceVersionBar.vue";
import WebFetchBar from "@/components/sources/viewers/WebFetchBar.vue";
import { kindIcon } from "@/components/sources/kinds";
import { useSourceActions } from "@/components/sources/useSourceActions";
import { previousVersion, useSourceView } from "@/components/sources/useSourceView";
import { useProjectShell } from "@/components/layout/projectShell";
import { TooltipHint } from "@/components/ui/tooltip";
import { errorText } from "@/lib/api";
import { sourceFullName } from "@/lib/sources/evidence";
import { saveBlob } from "@/lib/download";
import { rightsOf } from "@/lib/annotations/roles";
import type { SourceBrief, SourceCitation } from "@/lib/sources/types";

const props = defineProps<{ sourceKey: string }>();
const { t } = useI18n();
const shell = useProjectShell();
const view = useSourceView(() => props.sourceKey);
const { ctx, detail, shown, compare, selector, address } = view;
const actions = useSourceActions();
const canLink = computed(() => !ctx.guest && !!shell && rightsOf(shell.role.value).claim && ctx.manuscript.value);
const canDrag = computed(() => canLink.value);
const error = computed(() => view.error.value || actions.error.value);
/** A share-link guest on a confidential source: its name and pills, never its content. */
const withheld = computed(() => !!ctx.guest && !!detail.value?.confidential);

function onCompare(v: string | null) {
    if (v === null) return view.setQuery({ diff: null });
    view.setQuery({ diff: v || previousVersion(detail.value!.versions, shown.value)?.version || null });
}
function onVersion(v: string) {
    view.setQuery({ v: shown.value && v === detail.value?.head?.version ? null : v, diff: null });
}
function pickCited(c: SourceCitation) {
    view.setQuery({ v: c.version === detail.value?.head?.version ? null : c.version, sel: c.selector || null, diff: null });
}
async function download() {
    const d = detail.value;
    if (!d || !shown.value || !ctx.api.value) return;
    try {
        const text = await ctx.api.value.raw(d.key, shown.value.version);
        saveBlob(new Blob([text], { type: "text/plain" }), d.origin === "project_file" ? d.name : `${d.key}-v${shown.value.seq}-${d.name}`);
    } catch (err) {
        actions.error.value = errorText(err);
    }
}
async function setConfidential(value: boolean) {
    if (detail.value) await actions.setConfidential(detail.value, value);
    await view.load();
}
function saved(row: SourceBrief) {
    actions.store.upsert(row);
    void view.load();
}
</script>

<template>
    <div class="flex h-full min-h-0 w-full flex-col" data-source-view>
        <WorkbenchBar>
            <BarItem :priority="95"><ShowListButton :label="t('sources.showList')" /></BarItem>
            <template v-if="detail">
                <BarItem :priority="90" :flex="112" class="gap-2">
                    <component :is="kindIcon(detail.kind)" class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                    <div class="min-w-0">
                        <TooltipHint :text="detail.detail && sourceFullName(detail)" side="bottom" align="start"><SourceName :source="detail" class="text-sm leading-tight font-medium" data-source-name /></TooltipHint>
                        <p class="truncate text-[11px] leading-tight text-muted-foreground">
                            <MetaParts :parts="[{ text: detail.key, mono: true }, { text: detail.path, mono: true }, { text: t(`sources.origin.${detail.origin}`) }]" />
                        </p>
                    </div>
                </BarItem>
                <BarItem :priority="20" hideable><SourcePills :source="detail" :only="['confidential', 'changed', 'lost']" /></BarItem>
                <BarItem v-if="shown && !withheld" :priority="70" class="ml-auto">
                    <SourceVersionBar
                        :source="detail"
                        :shown="shown"
                        :compare="compare"
                        :can-edit="ctx.canEdit.value"
                        @version="onVersion"
                        @compare="onCompare"
                        @download="download"
                        @confidential="setConfidential"
                    />
                </BarItem>
            </template>
        </WorkbenchBar>
        <p v-if="error && !withheld" class="px-3 pb-1 text-xs text-destructive">{{ error }}</p>
        <div v-if="!detail" class="sheet flex flex-1 items-center justify-center p-6 text-sm text-muted-foreground">
            {{ view.loading.value ? t("shell.common.loading") : t("sources.view.missing") }}
        </div>
        <div v-else-if="withheld" class="sheet flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground" data-source-withheld>
            {{ t("sources.view.confidential") }}
        </div>
        <div v-else-if="!shown && detail.kind === 'web' && !detail.versions.length && ctx.api.value" class="sheet flex flex-1 flex-col" data-web-unfetched>
            <!-- A link before its first fetch: the fetch state (polled) and Refetch, no text yet. -->
            <WebFetchBar :api="ctx.api.value" :source="detail" :can-refetch="ctx.canEdit.value" @updated="saved" />
            <p v-if="detail.fetch?.state !== 'failed'" class="flex flex-1 items-center justify-center p-6 text-sm text-muted-foreground">{{ t("sources.web.notFetched") }}</p>
        </div>
        <div v-else-if="!shown" class="sheet flex flex-1 items-center justify-center p-6 text-sm text-muted-foreground">{{ t("sources.view.noVersion") }}</div>
        <div v-else class="sheet flex min-h-0 flex-1 flex-col overflow-hidden">
            <SourceSelectionBar
                :address="compare ? null : address"
                :hint="compare ? t('sources.selection.comparing') : detail.kind === 'html' ? t('sources.html.hint') : t('sources.selection.hint')"
                :kind="detail.kind"
                :project-id="ctx.projectId.value"
                :can-link="canLink"
                :can-drag="canDrag"
                @clear="view.setQuery({ sel: null })"
                @linked="view.load()"
            >
                <template #end><CitedSpans :evidence="detail.evidence" :selector="selector" @pick="pickCited" /></template>
            </SourceSelectionBar>
            <div class="min-h-0 flex-1">
                <SourceStage
                    v-if="ctx.api.value"
                    :api="ctx.api.value"
                    :source="detail"
                    :version="shown.version"
                    :head="shown.head"
                    :selector="selector"
                    mode="view"
                    :editable="ctx.canEdit.value"
                    :compare="compare?.version ?? null"
                    @select="(s) => view.setQuery({ sel: s })"
                    @saved="saved"
                />
            </div>
        </div>
    </div>
</template>
