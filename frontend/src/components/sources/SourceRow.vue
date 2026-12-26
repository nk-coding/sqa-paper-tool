<script setup lang="ts">
/**
 * One source in the Sources panel (list row rules: the whole row opens it, ↑/↓ via the list): kind
 * icon, name (where it is from in brackets), a meta line (key · project path · claims), the pills (`v3`, confidential, changed
 * upstream, lost). Over the row's end on hover, or once Tab reaches them: copy the address and, for
 * editors, a new version of an upload, the confidential flag (not for project files) and remove.
 */
import RowActionsToggle from "@/components/mobile/RowActionsToggle.vue";
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, type RouteLocationRaw } from "vue-router";
import { Check, Copy, Lock, LockOpen, Upload, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import MetaParts from "@/components/related/MetaParts.vue";
import { copyText } from "@/lib/paper";
import { TooltipHint } from "@/components/ui/tooltip";
import { sourceFullName } from "@/lib/sources/evidence";
import type { SourceBrief } from "@/lib/sources/types";
import { kindIcon } from "./kinds";
import SourceName from "./SourceName.vue";
import SourcePills from "./SourcePills.vue";

const props = defineProps<{ source: SourceBrief; to: RouteLocationRaw; canEdit: boolean; active?: boolean; busy?: boolean }>();
const emit = defineEmits<{ confidential: [value: boolean]; upload: [file: File]; remove: [] }>();
const { t } = useI18n();
const picker = ref<HTMLInputElement | null>(null);
const copied = ref(false);
const claims = computed(() => props.source.citations.claims);

async function copy() {
    copied.value = await copyText(props.source.address);
    window.setTimeout(() => (copied.value = false), 1200);
}
function picked(e: Event) {
    const el = e.target as HTMLInputElement;
    if (el.files?.[0]) emit("upload", el.files[0]);
    el.value = "";
}
</script>

<template>
    <div
        class="group row-focus relative flex items-start gap-1.5 py-1.5 pr-2 pl-3"
        :class="[active ? 'bg-accent' : 'hover:bg-accent/60', busy && 'opacity-50']"
        :data-source="source.key"
        data-row
    >
        <component :is="kindIcon(source.kind)" class="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
        <div class="min-w-0 flex-1">
            <TooltipHint :text="source.detail && sourceFullName(source)" side="right"><RouterLink :to="to" class="block after:absolute after:inset-0 after:content-['']" :aria-current="active ? 'page' : undefined" data-row-main>
                <SourceName :source="source" class="text-xs leading-snug font-medium" />
                <span class="block truncate text-[11px] text-muted-foreground">
                    <MetaParts
                        :parts="[
                            { text: source.key, mono: true },
                            source.origin === 'project_file' && { text: source.path },
                            !!claims && { text: t('sources.row.claims', { n: claims }, claims) },
                        ]"
                    />
                </span>
            </RouterLink></TooltipHint>
        </div>
        <span class="relative z-10 flex shrink-0 items-center pt-px group-hover:invisible group-has-[[data-row-actions]_:focus-visible]:invisible">
            <SourcePills :source="source" />
        </span>
        <RowActionsToggle />
        <!-- Overlaid on the row's end like the paper rows' actions (never re-wraps the name). -->
        <span
            class="pointer-events-none absolute top-1 right-2 z-10 hidden rounded-md bg-background opacity-0 group-focus-within:flex group-hover:pointer-events-auto group-hover:flex group-hover:opacity-100 has-[:focus-visible]:opacity-100"
            data-row-actions
        >
            <span class="flex items-center gap-0.5 rounded-md" :class="active ? 'bg-accent' : 'bg-accent/60'">
                <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('sources.row.copyAddress')" data-source-copy @click="copy">
                    <Check v-if="copied" class="size-3.5" /><Copy v-else class="size-3.5" />
                </TooltipButton>
                <TooltipButton v-if="canEdit && source.origin === 'upload'" variant="ghost" size="icon-xs" :tooltip="t('sources.row.newVersion')" data-source-new-version @click="picker?.click()">
                    <Upload class="size-3.5" />
                </TooltipButton>
                <TooltipButton
                    v-if="canEdit && !source.confidential_locked"
                    variant="ghost"
                    size="icon-xs"
                    :tooltip="source.confidential ? t('sources.confidential.on') : t('sources.confidential.off')"
                    :aria-pressed="source.confidential"
                    data-source-confidential
                    @click="emit('confidential', !source.confidential)"
                >
                    <Lock v-if="source.confidential" class="size-3.5" />
                    <LockOpen v-else class="size-3.5 text-muted-foreground" />
                </TooltipButton>
                <TooltipButton v-if="canEdit" variant="ghost" size="icon-xs" :tooltip="t('sources.row.remove')" data-source-remove @click="emit('remove')">
                    <X class="size-3.5" />
                </TooltipButton>
            </span>
        </span>
        <input v-if="canEdit && source.origin === 'upload'" ref="picker" type="file" class="hidden" @change="picked" />
    </div>
</template>
