<script setup lang="ts">
/**
 * The review margin's "review all" menu (editors): accept or reject every pending change of this
 * file, of one author in this file, or of the whole project. Stale ones are skipped and counted.
 * docs/develop/track-changes.md.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { ListChecks } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { personId, personName } from "@/lib/annotations/display";
import { useAnnotationsStore } from "@/lib/annotations/store";
import type { Suggestion } from "@/lib/annotations/types";

const props = defineProps<{ fileId: string | null }>();
const store = useAnnotationsStore();
const { t } = useI18n();

const here = computed(() => store.pending.filter((s) => s.anchor.file_id === props.fileId));
const authorKey = (s: Suggestion) => (s.author_kind === "agent" ? "agent" : personId(s.created_by) ?? "");
const authorName = (s: Suggestion) => (s.author_kind === "agent" ? t("annotations.review.agent") : personName(s.author ?? s.created_by) || t("annotations.review.member"));
/** Authors of this file's changes with their counts (only worth a section when there are several). */
const authors = computed(() => {
    const out = new Map<string, { key: string; name: string; n: number }>();
    for (const s of here.value) {
        const key = authorKey(s);
        const a = out.get(key) ?? { key, name: authorName(s), n: 0 };
        a.n++;
        out.set(key, a);
    }
    return [...out.values()].filter((a) => a.key);
});

async function decide(verdict: "accept" | "reject", scope: { file_id?: string; author?: string }) {
    const out = await store.decideAll(verdict, scope);
    // Shown in the margin's notice line; the stale ones stay listed under their state.
    if (out?.stale) store.error = t("trackChanges.all.stale", { n: out.stale }, out.stale);
}
const inFile = (author?: string) => ({ file_id: props.fileId ?? undefined, ...(author ? { author } : {}) });
</script>

<template>
    <DropdownMenu v-if="store.pending.length">
        <DropdownMenuTrigger as-child>
            <TooltipButton variant="ghost" size="icon-xs" side="bottom" :tooltip="t('trackChanges.all.title')" data-review-all><ListChecks /></TooltipButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="min-w-56 text-xs">
            <template v-if="here.length">
                <DropdownMenuLabel class="text-[11px] text-muted-foreground">{{ t("trackChanges.all.thisFile", { n: here.length }) }}</DropdownMenuLabel>
                <DropdownMenuItem class="text-xs" data-accept-all-file @select="decide('accept', inFile())">{{ t("trackChanges.all.accept") }}</DropdownMenuItem>
                <DropdownMenuItem class="text-xs" @select="decide('reject', inFile())">{{ t("trackChanges.all.reject") }}</DropdownMenuItem>
            </template>
            <template v-if="authors.length > 1">
                <DropdownMenuSeparator />
                <template v-for="a in authors" :key="a.key">
                    <DropdownMenuLabel class="truncate text-[11px] text-muted-foreground">{{ a.name }} · {{ a.n }}</DropdownMenuLabel>
                    <DropdownMenuItem class="text-xs" @select="decide('accept', inFile(a.key))">{{ t("trackChanges.all.acceptOf") }}</DropdownMenuItem>
                    <DropdownMenuItem class="text-xs" @select="decide('reject', inFile(a.key))">{{ t("trackChanges.all.rejectOf") }}</DropdownMenuItem>
                </template>
            </template>
            <DropdownMenuSeparator v-if="here.length" />
            <DropdownMenuLabel class="text-[11px] text-muted-foreground">{{ t("trackChanges.all.project", { n: store.pending.length }) }}</DropdownMenuLabel>
            <DropdownMenuItem class="text-xs" @select="decide('accept', {})">{{ t("trackChanges.all.accept") }}</DropdownMenuItem>
            <DropdownMenuItem class="text-xs" @select="decide('reject', {})">{{ t("trackChanges.all.reject") }}</DropdownMenuItem>
        </DropdownMenuContent>
    </DropdownMenu>
</template>
