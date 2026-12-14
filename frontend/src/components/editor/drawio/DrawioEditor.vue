<script setup lang="ts">
/**
 * A draw.io diagram (`.drawio`) in a tab (docs/develop/drawio.md): the export bar (target as the
 * `<!-- export: … -->` comment, status, "write the PDF now") with a Diagram | XML switch, then
 * either the draw.io editor (our self-hosted web app in embed mode, `useDrawioFrame.ts`) or the
 * file's XML in the ordinary project editor. The XML editor stays mounted either way: it holds the
 * file's live Y.Text, which the diagram reads and writes.
 *
 * The diagram is writable for those who may change the text directly; with track changes on (or
 * as a commenter) it is shown read-only and the XML view takes the tracked changes.
 */
import { computed, ref, toRef } from "vue";
import { useI18n } from "vue-i18n";
import { Code, Workflow } from "@lucide/vue";
import { appRoot } from "@/lib/basePath";
import { trackMode } from "@/lib/trackChanges/mode";
import type { Diagnostic, EditorFile } from "@/lib/writing/types";
import { useSettingsStore } from "@/stores/settings";
import CodeEditor from "../CodeEditor.vue";
import DiagramExportBar from "../diagrams/DiagramExportBar.vue";
import { useDiagramExport } from "../diagrams/useDiagramExport";
import Segmented from "../shell/Segmented.vue";
import type { SegmentedOption } from "../shell/segmented";
import { useSession } from "../shell/inject";
import { drawioUrl } from "./protocol";
import { useDrawioFrame } from "./useDrawioFrame";

const props = defineProps<{ file: EditorFile; readOnly: boolean; diagnostics: Diagnostic[]; active: boolean }>();
const { t, locale } = useI18n();
const session = useSession();
const tracking = trackMode(session.ctx);
const settings = useSettingsStore();

type View = "diagram" | "xml";
const view = ref<View>("diagram");
const views = computed<SegmentedOption<View>[]>(() => [
    { value: "diagram", label: t("editor.drawio.diagram"), icon: Workflow },
    { value: "xml", label: t("editor.drawio.xml"), icon: Code },
]);

/** Fixed for the frame's life: language and theme at start (theme changes reach it by `load`). */
const src = drawioUrl(`${appRoot()}/`, { lang: locale.value, dark: settings.isDark });
const iframe = ref<HTMLIFrameElement | null>(null);
const diagramReadOnly = computed(() => props.readOnly || !tracking.state.value.direct);
const { exportable, shown, broken } = useDrawioFrame(props.file.id, iframe, diagramReadOnly);
const exp = useDiagramExport(toRef(props, "file"), exportable, diagramReadOnly);
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col bg-background" data-testid="drawio-editor">
        <DiagramExportBar :exp="exp" :read-only="diagramReadOnly" :ready="!!exportable" :hint="t('editor.drawio.targetHint')">
            <Segmented v-model="view" size="row" :options="views" :label="t('editor.drawio.view')" data-testid="drawio-view" />
        </DiagramExportBar>
        <p v-if="broken" class="shrink-0 bg-destructive/10 px-3 py-1 text-xs text-destructive" data-testid="drawio-broken">
            {{ t("editor.drawio.broken") }}
        </p>
        <div class="relative flex min-h-0 flex-1 flex-col">
            <div v-show="view === 'xml'" class="flex min-h-0 flex-1 flex-col">
                <CodeEditor :file="file" :read-only="readOnly" :diagnostics="diagnostics" :active="active && view === 'xml'" />
            </div>
            <iframe
                v-show="view === 'diagram'"
                ref="iframe"
                :src="src"
                class="min-h-0 w-full flex-1 border-0"
                :title="t('editor.drawio.frameTitle', { path: file.path })"
                data-testid="drawio-frame"
            />
            <p v-if="view === 'diagram' && !shown" class="pointer-events-none absolute inset-0 flex items-center justify-center bg-background text-xs text-muted-foreground">
                {{ t("editor.drawio.starting") }}
            </p>
        </div>
    </div>
</template>
