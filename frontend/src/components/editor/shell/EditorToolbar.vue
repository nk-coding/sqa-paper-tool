<script setup lang="ts">
/**
 * The slim bar on top of the editor and PDF: compile (+ auto-compile), build status, first error,
 * track changes, presence, layout switch with the review margin's toggle beside it (in every layout:
 * the margin follows the editor, in the PDF layout the PDF, ADR 5) and downloads; while the PDF is
 * open in a window of its own, a notice with "Show here" takes the layout switch's place — the main area's part
 * of the workbench's top bar (WorkbenchBar adds the project name and the chat toggle). The word count
 * is in the Compile menu. Members, share links, history and project settings
 * live in the project rail (docs/REORG.md §6).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { CircleAlert } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { countsOf, firstError } from "@/lib/writing/diagnostics";
import type { EditorLayout } from "@/lib/writing/prefs";
import BuildStatusPill from "./BuildStatusPill.vue";
import CompileMenu from "./CompileMenu.vue";
import DownloadMenu from "./DownloadMenu.vue";
import PresenceAvatars from "./PresenceAvatars.vue";
import Segmented from "./Segmented.vue";
import WorkbenchBar from "./WorkbenchBar.vue";
import { TrackChangesToggle } from "../trackChanges";
import { ReviewToggle } from "../annotations";
import { useSession } from "./inject";
import PdfWindowNotice from "../pdf/PdfWindowNotice.vue";

const { t } = useI18n();
const session = useSession();
const { ctx } = session;

const layouts = computed(() => (["source", "both", "pdf"] as EditorLayout[]).map((v) => ({ value: v, label: t(`editor.layout.${v}`) })));
const errors = computed(() => countsOf(session.builds.lastBuild.value).errors);

function gotoFirstError() {
    const d = firstError(session.builds.lastBuild.value?.diagnostics ?? []);
    if (d?.file) ctx.openPath(d.file, d.line ? { line: d.line } : undefined);
    session.problemsOpen.value = true;
}
</script>

<template>
    <WorkbenchBar data-testid="editor-toolbar">
        <CompileMenu />
        <BuildStatusPill />
        <TooltipButton v-if="errors" variant="ghost" size="icon-sm" class="size-7" side="bottom" :tooltip="t('editor.problems.firstError')" @click="gotoFirstError">
            <CircleAlert class="size-4 text-destructive" />
        </TooltipButton>
        <TrackChangesToggle />
        <span v-if="!ctx.canEdit.value" class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">
            {{ t(`editor.role.${ctx.role.value}`) }}
        </span>

        <div class="ml-auto flex shrink-0 items-center gap-1.5">
            <PresenceAvatars />
            <PdfWindowNotice v-if="session.pdfWindow.detached.value" />
            <Segmented v-else v-model="session.layout.value" size="bar" :options="layouts" :label="t('editor.layout.label')" />
            <ReviewToggle :document="session.shownLayout.value === 'pdf'" />
            <DownloadMenu />
        </div>
    </WorkbenchBar>
</template>
