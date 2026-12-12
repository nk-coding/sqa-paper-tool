<script setup lang="ts">
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { Wrench } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { UnresolvedKey } from "@/lib/annotations/types";
import type { Paper } from "@/types";
import PaperSearch from "./PaperSearch.vue";

/** A `\cite` key nothing resolves: where it is cited, and the quick-fix (a project paper keeps the key, or an identifier is registered). */
defineProps<{ entry: UnresolvedKey; canFix: boolean; busy: boolean }>();
const emit = defineEmits<{ open: [path: string, line: number]; addPaper: [paper: Paper]; register: [identifier: string] }>();
const { t } = useI18n();
const fixing = ref(false);
const showAll = ref(false);
const SHOWN = 6;
const identifier = ref("");
</script>

<template>
    <li class="space-y-1 px-3 py-1.5 text-xs" :class="busy && 'opacity-60'">
        <div class="flex items-center gap-1.5">
            <span class="truncate font-mono font-medium text-destructive">{{ entry.key }}</span>
            <span class="flex min-w-0 flex-1 flex-wrap gap-x-1.5 text-[11px] text-muted-foreground">
                <button v-for="s in showAll ? entry.sites : entry.sites.slice(0, SHOWN)" :key="`${s.path}:${s.line}`" type="button" class="font-mono hover:underline" @click="emit('open', s.path, s.line)">{{ s.path }}:{{ s.line }}</button>
                <button v-if="!showAll && entry.sites.length > SHOWN" type="button" class="hover:underline" @click="showAll = true">{{ t("annotations.refs.moreSites", { n: entry.sites.length - SHOWN }) }}</button>
            </span>
            <TooltipButton v-if="canFix" variant="ghost" size="icon-xs" :tooltip="t('annotations.refs.quickFix')" @click="fixing = !fixing"><Wrench /></TooltipButton>
        </div>
        <div v-if="fixing" class="space-y-1.5 rounded-md bg-panel-header p-2">
            <PaperSearch :placeholder="t('annotations.refs.searchPapers')" @pick="emit('addPaper', $event)" />
            <form class="flex gap-1" @submit.prevent="identifier.trim() && emit('register', identifier.trim())">
                <Input v-model="identifier" class="h-7 text-xs md:text-xs" :placeholder="t('annotations.refs.identifier')" />
                <Button type="submit" size="xs" variant="outline" :disabled="!identifier.trim() || busy">{{ t("annotations.refs.register") }}</Button>
            </form>
        </div>
    </li>
</template>
