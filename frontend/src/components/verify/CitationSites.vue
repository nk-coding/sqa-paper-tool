<script setup lang="ts">
/**
 * The Claims area's "Citations without claim": every `\cite` site no claim covers yet, one row per
 * site (file:line, cite keys, its sentence). A row opens the sentence in the editor; "Create claim"
 * (editors) makes the citation claim on that sentence in one click and the area then shows it, with
 * evidence suggested from the cited papers. Nothing is created without that click.
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { RefreshCw } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import type { ScanSite } from "@/lib/annotations/types";
import { useRowListKeys } from "@/lib/rowList";
import { siteKey } from "./useUnlinkedCitations";

defineProps<{ sites: ScanSite[]; canCreate: boolean; busy: string | null; loaded: boolean }>();
const emit = defineEmits<{ open: [site: ScanSite]; create: [site: ScanSite]; refresh: [] }>();
const { t } = useI18n();
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-claims-citations>
        <div class="flex h-9 shrink-0 items-center gap-2 bg-panel-header px-3 text-xs text-muted-foreground">
            <p class="min-w-0 flex-1 truncate">{{ t("annotations.verify.citations.hint") }}</p>
            <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.common.refresh')" :disabled="busy === 'scan'" @click="emit('refresh')"><RefreshCw /></TooltipButton>
        </div>
        <div ref="list" class="min-h-0 flex-1 overflow-auto">
            <p v-if="!loaded" class="p-6 text-sm text-muted-foreground">{{ t("shell.common.loading") }}</p>
            <p v-else-if="!sites.length" class="p-6 text-center text-sm text-muted-foreground">{{ t("annotations.verify.citations.empty") }}</p>
            <ul class="divide-y divide-border">
                <li v-for="s in sites" :key="siteKey(s)" class="flex items-start gap-3 px-3 py-2" :data-claims-site="siteKey(s)">
                    <button type="button" class="row-focus min-w-0 flex-1 rounded-sm text-left" data-row @click="emit('open', s)">
                        <span class="block truncate font-mono text-[11px] text-muted-foreground">{{ s.path }}:{{ s.line }} · {{ s.keys.join(", ") }}</span>
                        <span class="mt-0.5 line-clamp-2 block border-l-2 border-seam pl-2 text-xs text-muted-foreground italic">{{ s.sentence }}</span>
                    </button>
                    <Button v-if="canCreate" variant="outline" size="xs" class="shrink-0" :disabled="busy === siteKey(s)" data-claims-create @click="emit('create', s)">
                        {{ t("annotations.claims.createClaim") }}
                    </Button>
                </li>
            </ul>
        </div>
    </div>
</template>
