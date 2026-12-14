<script setup lang="ts">
/**
 * The slim bar on top of the editor and PDF: compile (+ auto-compile), build status, first error,
 * track changes, presence, word count, layout switch and downloads — the main area's part of the workbench's top bar
 * (WorkbenchBar adds the project name and the chat toggle). The review margin toggle sits in the
 * editor's tab strip. Members, share links, history and project settings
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
import WordCount from "./WordCount.vue";
import WorkbenchBar from "./WorkbenchBar.vue";
import { TrackChangesToggle } from "../trackChanges";
import { useSession } from "./inject";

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
            <WordCount />
            <Segmented v-model="session.layout.value" size="bar" :options="layouts" :label="t('editor.layout.label')" />
            <DownloadMenu />
        </div>
    </WorkbenchBar>
</template>
