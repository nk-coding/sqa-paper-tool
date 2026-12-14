<script setup lang="ts">
/**
 * The slim bar above a diagram, for every diagram language (docs/develop/diagrams.md): the PDF
 * target (kept in the diagram's source, edited here or in the text), the export status and "write
 * the PDF now". Readers see the target; only editors change or export.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { FileDown } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TooltipHint } from "@/components/ui/tooltip";
import { isValidExportTarget, NO_EXPORT, type ExportTarget } from "@/lib/diagrams/exportTarget";
import type { DiagramExport } from "./useDiagramExport";

/** `hint`: how this language stores the target (e.g. "the `// export:` line"). */
const props = defineProps<{ exp: DiagramExport; readOnly: boolean; ready: boolean; hint: string }>();
const { t, locale } = useI18n();

const shown = (target: ExportTarget) => (target.kind === "file" ? target.path : target.kind === "none" ? NO_EXPORT : target.value);
const draft = ref("");
const editing = ref(false);
watch(() => shown(props.exp.target.value), (v) => !editing.value && (draft.value = v), { immediate: true });
const draftInvalid = computed(() => {
    const v = draft.value.trim();
    return v !== "" && v.toLowerCase() !== NO_EXPORT && !isValidExportTarget(v);
});

function commit(): void {
    editing.value = false;
    const v = draft.value.trim();
    const current = shown(props.exp.target.value);
    if (!v || draftInvalid.value || v === current) {
        if (!draftInvalid.value) draft.value = current;
        return;
    }
    props.exp.setTarget(v);
}

const status = computed(() => {
    const { busy, target, outcome } = props.exp;
    if (busy.value) return { text: t("editor.diagramExport.exporting"), error: false };
    if (target.value.kind === "none") return { text: t("editor.diagramExport.off"), error: false };
    const o = outcome.value;
    if (o?.status === "exported") {
        return { text: t("editor.diagramExport.exported", { time: o.at.toLocaleTimeString(locale.value, { hour: "2-digit", minute: "2-digit" }) }), error: false };
    }
    if (o?.status !== "failed") return null;
    const detail = o.reason === "hasErrors" ? t("editor.diagramExport.hasErrors") : o.reason === "invalidTarget" ? t("editor.diagramExport.invalidTarget") : o.detail ?? "";
    return { text: t("editor.diagramExport.failed", { detail }), error: true };
});
</script>

<template>
    <div class="flex h-9 shrink-0 items-center gap-2 bg-panel-header px-2">
        <span class="text-xs font-medium text-muted-foreground">{{ t("editor.diagramExport.target") }}</span>
        <TooltipHint :text="hint" side="bottom">
            <Input
                v-model="draft"
                class="h-7 max-w-72 min-w-32 flex-1 px-2 font-mono text-xs md:text-xs"
                :aria-label="t('editor.diagramExport.targetLabel')"
                :aria-invalid="draftInvalid || exp.target.value.kind === 'invalid' || undefined"
                :disabled="readOnly"
                data-testid="diagram-export-target"
                @focus="editing = true"
                @blur="commit"
                @keydown.enter.prevent="($event.target as HTMLInputElement).blur()"
                @keydown.escape="draft = shown(exp.target.value); ($event.target as HTMLInputElement).blur()"
            />
        </TooltipHint>
        <p v-if="draftInvalid" class="min-w-0 truncate text-xs text-destructive">{{ t("editor.diagramExport.invalidTarget") }}</p>
        <p v-else-if="status" class="min-w-0 truncate text-xs" :class="status.error ? 'text-destructive' : 'text-muted-foreground'" data-testid="diagram-export-status">
            {{ status.text }}
        </p>
        <span class="flex-1" />
        <!-- A language's own controls (e.g. draw.io's Diagram | XML switch). -->
        <slot />
        <TooltipButton
            v-if="!readOnly"
            variant="ghost"
            size="icon-sm"
            side="bottom"
            align="end"
            :tooltip="t('editor.diagramExport.export')"
            :disabled="!ready || exp.busy.value || exp.target.value.kind !== 'file'"
            data-testid="diagram-export"
            @click="exp.exportNow()"
        >
            <FileDown class="size-4" />
        </TooltipButton>
    </div>
</template>
