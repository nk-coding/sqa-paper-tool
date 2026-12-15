<script setup lang="ts">
/**
 * The source view's controls: the version switch (`v3 · date`, the head marked), *Compare* with an
 * older version (Monaco's diff for text), download the version's bytes, and for editors the
 * confidential flag (project files stay open).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Download, GitCompareArrows, Lock } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { TooltipHint } from "@/components/ui/tooltip";
import { formatDateTime } from "@/lib/format";
import type { SourceDetail, SourceVersion } from "@/lib/sources/types";

const props = defineProps<{ source: SourceDetail; shown: SourceVersion; compare: SourceVersion | null; canEdit: boolean }>();
const emit = defineEmits<{ version: [v: string]; compare: [v: string | null]; download: []; confidential: [value: boolean] }>();
const { t, locale } = useI18n();
const label = (v: SourceVersion) => `v${v.seq} · ${formatDateTime(v.created_at, locale.value)}${v.head ? ` · ${t("sources.view.head")}` : ""}`;
const short = (v: SourceVersion) => `v${v.seq}${v.head ? ` · ${t("sources.view.head")}` : ""}`;
const older = computed(() => props.source.versions.filter((v) => v.seq < props.shown.seq));
</script>

<template>
    <div class="flex shrink-0 items-center gap-1.5" data-source-versions>
        <TooltipHint v-if="compare" :text="t('sources.view.compareWith')">
            <span class="flex items-center">
                <Select :model-value="compare.version" @update:model-value="(v) => emit('compare', String(v))">
                    <SelectTrigger size="xs" class="h-7 max-w-52 text-xs" :aria-label="t('sources.view.compareWith')" data-source-compare-from><SelectValue>v{{ compare.seq }}</SelectValue></SelectTrigger>
                    <SelectContent>
                        <SelectItem v-for="v in older" :key="v.id" :value="v.version" class="text-xs">{{ label(v) }}</SelectItem>
                    </SelectContent>
                </Select>
            </span>
        </TooltipHint>
        <span v-if="compare" class="text-xs text-muted-foreground">→</span>
        <Select :model-value="shown.version" @update:model-value="(v) => emit('version', String(v))">
            <SelectTrigger size="xs" class="h-7 max-w-60 text-xs" :aria-label="t('sources.view.version')" data-source-version><SelectValue>{{ short(shown) }}</SelectValue></SelectTrigger>
            <SelectContent>
                <SelectItem v-for="v in source.versions" :key="v.id" :value="v.version" class="text-xs">{{ label(v) }}</SelectItem>
            </SelectContent>
        </Select>
        <TooltipButton
            v-if="older.length || compare"
            variant="ghost"
            size="icon-sm"
            class="size-7"
            :class="compare && 'bg-accent'"
            :aria-pressed="!!compare"
            :tooltip="compare ? t('sources.view.compareOff') : t('sources.view.compare')"
            data-source-compare
            @click="emit('compare', compare ? null : '')"
        >
            <GitCompareArrows class="size-4" />
        </TooltipButton>
        <TooltipButton variant="ghost" size="icon-sm" class="size-7" :tooltip="t('sources.view.download')" data-source-download @click="emit('download')">
            <Download class="size-4" />
        </TooltipButton>
        <TooltipHint v-if="canEdit" :text="source.confidential_locked ? t(source.confidential ? 'library.unflag.locked' : 'sources.confidential.locked') : t('sources.confidential.hint')">
            <label class="flex items-center gap-1.5 pl-1 text-xs">
                <Lock class="size-3.5 text-muted-foreground" />{{ t("sources.confidential.label") }}
                <Switch :model-value="source.confidential" :disabled="source.confidential_locked" data-source-confidential-switch @update:model-value="(v) => emit('confidential', !!v)" />
            </label>
        </TooltipHint>
    </div>
</template>
