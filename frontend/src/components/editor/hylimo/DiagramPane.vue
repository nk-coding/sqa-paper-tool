<script setup lang="ts">
/**
 * The right half of the hybrid editor: a slim bar with the diagram's PDF target (the header line
 * `// export: …`, edited here or in the text) and "write the PDF now", above the live canvas.
 * Readers see the target and the picture; only editors change or export.
 */
import { computed, ref, toRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { FileDown } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TooltipHint } from "@/components/ui/tooltip";
import { isValidExportTarget, NO_EXPORT, type ExportTarget } from "@/lib/hylimo/diagrams";
import type { EditorFile } from "@/lib/writing/types";
import DiagramCanvas from "./DiagramCanvas.vue";
import { useDiagramExport } from "./useDiagramExport";
import { useDiagramServer } from "./useDiagramServer";

const props = defineProps<{ file: EditorFile; readOnly: boolean }>();
const { t, locale } = useI18n();
const { bound, failed } = useDiagramServer(props.file.id);
const exp = useDiagramExport(toRef(props, "file"), bound, toRef(props, "readOnly"));

const shown = (target: ExportTarget) => (target.kind === "file" ? target.path : target.kind === "none" ? NO_EXPORT : target.value);
const draft = ref("");
const editing = ref(false);
watch(() => shown(exp.target.value), (v) => !editing.value && (draft.value = v), { immediate: true });
const draftInvalid = computed(() => {
    const v = draft.value.trim();
    return v !== "" && v.toLowerCase() !== NO_EXPORT && !isValidExportTarget(v);
});

function commit(): void {
    editing.value = false;
    const v = draft.value.trim();
    if (!v || draftInvalid.value || v === shown(exp.target.value)) {
        if (!draftInvalid.value) draft.value = shown(exp.target.value);
        return;
    }
    exp.setTarget(v);
}

const status = computed(() => {
    if (exp.busy.value) return { text: t("editor.hylimo.exporting"), error: false };
    if (exp.target.value.kind === "none") return { text: t("editor.hylimo.off"), error: false };
    const o = exp.outcome.value;
    if (o?.status === "exported") return { text: t("editor.hylimo.exported", { time: o.at.toLocaleTimeString(locale.value, { hour: "2-digit", minute: "2-digit" }) }), error: false };
    if (o?.status !== "failed") return null;
    const detail = o.reason === "hasErrors" ? t("editor.hylimo.hasErrors") : o.reason === "invalidTarget" ? t("editor.hylimo.invalidTarget") : o.detail ?? "";
    return { text: t("editor.hylimo.failed", { detail }), error: true };
});
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col bg-background" data-testid="hylimo-diagram">
        <div class="flex h-9 shrink-0 items-center gap-2 bg-panel-header px-2">
            <span class="text-xs font-medium text-muted-foreground">{{ t("editor.hylimo.target") }}</span>
            <TooltipHint :text="t('editor.hylimo.targetHint')" side="bottom">
                <Input
                    v-model="draft"
                    class="h-7 max-w-72 min-w-32 flex-1 px-2 font-mono text-xs md:text-xs"
                    :aria-label="t('editor.hylimo.targetLabel')"
                    :aria-invalid="draftInvalid || exp.target.value.kind === 'invalid' || undefined"
                    :disabled="readOnly"
                    data-testid="hylimo-export-target"
                    @focus="editing = true"
                    @blur="commit"
                    @keydown.enter.prevent="($event.target as HTMLInputElement).blur()"
                    @keydown.escape="draft = shown(exp.target.value); ($event.target as HTMLInputElement).blur()"
                />
            </TooltipHint>
            <p v-if="draftInvalid" class="min-w-0 truncate text-xs text-destructive">{{ t("editor.hylimo.invalidTarget") }}</p>
            <p v-else-if="status" class="min-w-0 truncate text-xs" :class="status.error ? 'text-destructive' : 'text-muted-foreground'" data-testid="hylimo-export-status">
                {{ status.text }}
            </p>
            <span class="flex-1" />
            <TooltipButton
                v-if="!readOnly"
                variant="ghost"
                size="icon-sm"
                side="bottom"
                align="end"
                :tooltip="t('editor.hylimo.export')"
                :disabled="!bound || exp.busy.value || exp.target.value.kind !== 'file'"
                data-testid="hylimo-export"
                @click="exp.exportNow()"
            >
                <FileDown class="size-4" />
            </TooltipButton>
        </div>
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
