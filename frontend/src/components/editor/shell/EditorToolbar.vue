<script setup lang="ts">
/**
 * The slim bar on top of the editor and PDF: compile (+ auto-compile), build status, first error,
 * track changes, presence, layout switch with the review margin's toggle beside it (in every layout:
 * the margin follows the editor, in the PDF layout the PDF, ADR 5) and downloads; while the PDF is
 * open in a window of its own, a notice with "Show here" takes the layout switch's place — the main area's part
 * of the workbench's top bar (WorkbenchBar adds the project name and the chat toggle). The word count
 * is in the Compile menu. Members, share links, history and project settings
 * live in the project rail (docs/REORG.md §6).
 * Narrow (a fitting bar, priorities below): presence and the role pill go first, downloads, track
 * changes and the first-error jump move into "…", compile, the build status and the layout switch
 * lose their words; compile, the layout switch and the review toggle stay.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { CircleAlert, Code, Columns2, FileText } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu";
import { BarItem } from "@/components/layout/bar";
import { countsOf, firstError } from "@/lib/writing/diagnostics";
import type { EditorLayout } from "@/lib/writing/prefs";
import BuildStatusPill from "./BuildStatusPill.vue";
import CompileMenu from "./CompileMenu.vue";
import DownloadMenu from "./DownloadMenu.vue";
import DownloadMenuItems from "./DownloadMenuItems.vue";
import PresenceAvatars from "./PresenceAvatars.vue";
import Segmented from "./Segmented.vue";
import WorkbenchBar from "./WorkbenchBar.vue";
import { useDownloads } from "./useDownloads";
import { TrackChangesToggle } from "../trackChanges";
import { ReviewToggle } from "../annotations";
import { useSession } from "./inject";
import PdfWindowNotice from "../pdf/PdfWindowNotice.vue";

const { t } = useI18n();
const session = useSession();
const { ctx } = session;
const downloads = useDownloads();

const LAYOUT_ICONS = { source: Code, both: Columns2, pdf: FileText } as const;
const layouts = (icons: boolean) =>
    (["source", "both", "pdf"] as EditorLayout[]).map((v) => ({ value: v, label: t(`editor.layout.${v}`), icon: icons ? LAYOUT_ICONS[v] : undefined }));
const errors = computed(() => countsOf(session.builds.lastBuild.value).errors);

function gotoFirstError() {
    const d = firstError(session.builds.lastBuild.value?.diagnostics ?? []);
    if (d?.file) ctx.openPath(d.file, d.line ? { line: d.line } : undefined);
    session.problemsOpen.value = true;
}
</script>

<template>
    <WorkbenchBar data-testid="editor-toolbar">
        <BarItem v-slot="{ compact }" :priority="85" compact><CompileMenu :compact="compact" /></BarItem>
        <BarItem v-slot="{ compact }" :priority="60" compact hideable><BuildStatusPill :compact="compact" /></BarItem>
        <BarItem v-if="errors" :priority="55">
            <TooltipButton variant="ghost" size="icon-sm" class="size-7" side="bottom" :tooltip="t('editor.problems.firstError')" @click="gotoFirstError">
                <CircleAlert class="size-4 text-destructive" />
            </TooltipButton>
            <template #menu>
                <DropdownMenuItem @select="gotoFirstError"><CircleAlert class="text-destructive" />{{ t("editor.problems.firstError") }}</DropdownMenuItem>
            </template>
        </BarItem>
        <BarItem :priority="50">
            <TrackChangesToggle />
            <template #menu><TrackChangesToggle menu /></template>
        </BarItem>
        <BarItem v-if="!ctx.canEdit.value" :priority="30" hideable>
            <span class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{{ t(`editor.role.${ctx.role.value}`) }}</span>
        </BarItem>

        <div class="ml-auto flex shrink-0 items-center gap-1.5">
            <BarItem :priority="20" hideable><PresenceAvatars /></BarItem>
            <BarItem v-if="session.pdfWindow.detached.value" v-slot="{ compact }" :priority="80" compact><PdfWindowNotice :compact="compact" /></BarItem>
            <BarItem v-else v-slot="{ compact }" :priority="80" compact>
                <Segmented v-model="session.layout.value" size="bar" :options="layouts(compact)" :icon-only="compact" :label="t('editor.layout.label')" />
            </BarItem>
            <BarItem :priority="75"><ReviewToggle :document="session.shownLayout.value === 'pdf'" /></BarItem>
            <BarItem :priority="40">
                <DownloadMenu :downloads="downloads" />
                <template #menu><DownloadMenuItems :downloads="downloads" /></template>
            </BarItem>
        </div>
    </WorkbenchBar>
</template>
