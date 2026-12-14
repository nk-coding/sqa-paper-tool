<script setup lang="ts">
/**
 * The right half of the hybrid editor: the export bar (`diagrams/DiagramExportBar.vue`, the target
 * being the header line `// export: …`) above the live canvas. Readers see the target and the
 * picture; only editors change or export.
 */
import { computed, toRef } from "vue";
import { useI18n } from "vue-i18n";
import type { EditorFile } from "@/lib/writing/types";
import DiagramExportBar from "../diagrams/DiagramExportBar.vue";
import { useDiagramExport } from "../diagrams/useDiagramExport";
import DiagramCanvas from "./DiagramCanvas.vue";
import { exportable, useDiagramServer } from "./useDiagramServer";

const props = defineProps<{ file: EditorFile; readOnly: boolean }>();
const { t } = useI18n();
const { bound, failed } = useDiagramServer(props.file.id);
const exp = useDiagramExport(toRef(props, "file"), computed(() => (bound.value ? exportable(bound.value) : null)), toRef(props, "readOnly"));
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col bg-background" data-testid="hylimo-diagram">
        <DiagramExportBar :exp="exp" :read-only="readOnly" :ready="!!bound" :hint="t('editor.hylimo.targetHint')" />
        <div class="relative min-h-0 flex-1">
            <DiagramCanvas
                v-if="bound"
                :server="bound.server"
                :uri="bound.uri"
                :read-only="readOnly"
                :undo="() => bound?.editor.getAction('sqa.undo')?.run()"
                :redo="() => bound?.editor.getAction('sqa.redo')?.run()"
            />
            <p v-if="failed" class="absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-destructive">
                {{ t("editor.hylimo.engineFailed", { detail: failed }) }}
            </p>
            <p v-else-if="!bound" class="absolute inset-0 flex items-center justify-center text-xs text-muted-foreground">
                {{ t("editor.hylimo.starting") }}
            </p>
        </div>
    </div>
</template>
