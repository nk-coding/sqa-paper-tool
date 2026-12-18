<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RefreshCw } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { scanToClaimBody, unlinkedSites } from "@/lib/annotations/scan";
import { statusCounts } from "@/lib/annotations/status";
import { CLAIM_STATUSES, type Claim, type ClaimStatus, type ScanSite } from "@/lib/annotations/types";
import { useClaimActions } from "./claimActions";
import { relRange } from "./editor/rel";
import ClaimRow from "./parts/ClaimRow.vue";
import PanelBar from "./parts/PanelBar.vue";
import QuoteText from "./parts/QuoteText.vue";
import { useAnnotations } from "./useAnnotations";
import { useValidationGroups } from "@/components/verify/groups/useValidationGroups";
import { ALL_GROUPS, inScope, scopeLabel, UNGROUPED } from "@/lib/annotations/groups";

/**
 * All claims of the project (a tab of Related work): filter by status and file, status pills,
 * evidence, check again now, suggested or hand-picked evidence, open evidence in the reader, jump to
 * the passage, filter by validation group (each row shows its group; editors move claims). Below: cite sites without a claim ("unlinked citations", one click → claim +
 * evidence suggestions) and claims whose text is gone ("orphaned"; re-attach opens the file
 * and the review margin asks for the new passage). New claims on a selection come from the
 * editor's selection menu (review margin).
 */
const a = useAnnotations();
const { ctx, store, rights, notice, busy, onEvents, run, scrollToFocus, pathOf } = a;
const { candidates, checks, claimsApi, created, handlers } = useClaimActions(a);
const { t } = useI18n();
const vg = useValidationGroups(a);
const groupFilter = ref<string>(ALL_GROUPS);

/** reka's Select has no empty value, so "no filter" is a value of its own. */
const ALL = "*";
const status = ref<string>(ALL);
const fileFilter = ref<string>(ALL);
const sites = ref<ScanSite[]>([]);
const root = ref<HTMLElement | null>(null);
scrollToFocus("claim", root);

const counts = computed(() => statusCounts(store.claims));
/** The trigger's label is rendered here: reka's SelectValue keeps the item text of its first render ("(0)"). */
const statusLabel = computed(() => status.value === ALL
    ? t("annotations.claims.allStatuses", { n: store.claims.length })
    : `${t(`annotations.status.${status.value}`)} (${counts.value[status.value as ClaimStatus] ?? 0})`);
const files = computed(() => {
    const ids = new Set(store.claims.map((c) => c.anchor.file_id).filter((id): id is string => !!id));
    return [...ids].map((id) => ({ id, path: pathOf(id) || id })).sort((x, y) => x.path.localeCompare(y.path));
});
const inFile = (fileId: string | null | undefined) => fileFilter.value === ALL || fileId === fileFilter.value;
const inFilter = (c: Claim) => (status.value === ALL || c.status === status.value) && inFile(c.anchor.file_id) && inScope(c, groupFilter.value);
const placed = computed(() => store.claims.filter((c) => c.anchor.state !== "orphaned" && inFilter(c)));
const orphaned = computed(() => store.claims.filter((c) => c.anchor.state === "orphaned" && inFilter(c)));
const unlinked = computed(() => unlinkedSites(sites.value).filter((s) => inFile(s.file_id)));

const loadScan = () => run("scan", async () => void (sites.value = await claimsApi().scan()));
onMounted(loadScan);
onEvents(["claims", "files"], () => void loadScan());

async function createFromSite(site: ScanSite) {
    const encode = (fileId: string, start: number, end: number) => {
        const r = relRange(ctx.getYText(fileId), fileId, start, end);
        return r.rel_start && r.rel_end ? { rel_start: r.rel_start, rel_end: r.rel_end } : null;
    };
    const { kind, ...range } = scanToClaimBody(site, encode);
    await created(await run(`site:${site.start}`, () => claimsApi().create(range, kind)));
    await loadScan();
}
const TRIGGER = "min-w-0 max-w-56 text-xs";
const SECTION = "flex items-center border-y border-border bg-panel-header px-3 py-1 text-[11px] font-medium text-muted-foreground";
</script>

<template>
    <div ref="root" class="flex h-full min-h-0 flex-col" data-claims-overview>
        <PanelBar>
            <Select v-model="status">
                <SelectTrigger size="xs" :class="TRIGGER" :aria-label="t('annotations.claims.filterStatus')"><SelectValue>{{ statusLabel }}</SelectValue></SelectTrigger>
                <SelectContent>
                    <SelectItem :value="ALL" class="text-xs">{{ t("annotations.claims.allStatuses", { n: store.claims.length }) }}</SelectItem>
                    <SelectItem v-for="s in CLAIM_STATUSES" :key="s" :value="s" class="text-xs">{{ t(`annotations.status.${s}`) }} ({{ counts[s] }})</SelectItem>
                </SelectContent>
            </Select>
            <Select v-model="fileFilter">
                <SelectTrigger size="xs" :class="TRIGGER" :aria-label="t('annotations.claims.filterFile')"><SelectValue /></SelectTrigger>
                <SelectContent>
                    <SelectItem :value="ALL" class="text-xs">{{ t("annotations.common.allFiles") }}</SelectItem>
                    <SelectItem v-for="f in files" :key="f.id" :value="f.id" class="font-mono text-xs">{{ f.path }}</SelectItem>
                </SelectContent>
            </Select>
            <Select v-if="vg.store.groups.length" v-model="groupFilter">
                <SelectTrigger size="xs" :class="TRIGGER" :aria-label="t('annotations.groups.filter')" data-claims-group-filter><SelectValue>{{ scopeLabel(groupFilter, vg.store.groups, t) }}</SelectValue></SelectTrigger>
                <SelectContent>
                    <SelectItem :value="ALL_GROUPS" class="text-xs">{{ t("annotations.groups.all") }}</SelectItem>
                    <SelectItem v-for="g in vg.store.groups" :key="g.id" :value="g.id" class="text-xs">{{ g.name }} ({{ g.progress.verified }}/{{ g.progress.total }})</SelectItem>
                    <SelectItem :value="UNGROUPED" class="text-xs">{{ t("annotations.groups.ungrouped") }}</SelectItem>
                </SelectContent>
            </Select>
        </PanelBar>
        <p v-if="notice || store.error" class="px-3 py-1 text-xs text-destructive">{{ notice || store.error }}</p>
        <div class="min-h-0 flex-1 overflow-y-auto">
            <p v-if="!placed.length" class="p-4 text-xs text-muted-foreground">{{ t("annotations.claims.empty") }}</p>
            <ul class="divide-y divide-border">
                <ClaimRow
                    v-for="c in placed"
                    :key="c.id"
                    :claim="c"
                    :path="pathOf(c.anchor.file_id)"
                    :active="store.focus?.id === c.id"
                    :can-edit="rights.claim"
                    :can-pick="!ctx.shareToken"
                    :busy="busy === c.id"
                    :candidates="candidates.get(c.id) ?? null"
                    :manual-check="checks.get(c.id) ?? null"
                    v-on="handlers(c)"
                />
            </ul>
            <div :class="SECTION">
                <p class="flex-1">{{ t("annotations.claims.unlinked", { n: unlinked.length }) }}</p>
                <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.common.refresh')" :disabled="busy === 'scan'" @click="loadScan"><RefreshCw /></TooltipButton>
            </div>
            <ul class="divide-y divide-border">
                <li v-for="s in unlinked" :key="`${s.file_id}:${s.start}`" class="space-y-1 px-3 py-2">
                    <button type="button" class="block w-full text-left" @click="ctx.openFile(s.file_id, { from: s.start, to: s.end }, { pdf: true })">
                        <p class="truncate font-mono text-[11px] text-muted-foreground">{{ s.path }}:{{ s.line }} · {{ s.keys.join(", ") }}</p>
                        <QuoteText :text="s.sentence" />
                    </button>
                    <Button v-if="rights.claim" variant="outline" size="xs" :disabled="busy === `site:${s.start}`" @click="createFromSite(s)">{{ t("annotations.claims.createClaim") }}</Button>
                </li>
            </ul>
            <template v-if="orphaned.length">
                <p :class="SECTION">{{ t("annotations.common.orphaned", { n: orphaned.length }) }}</p>
                <ul class="divide-y divide-border">
                    <ClaimRow
                        v-for="c in orphaned"
                        :key="c.id"
                        :claim="c"
                        :path="pathOf(c.anchor.file_id)"
                        :active="store.focus?.id === c.id"
                        :can-edit="rights.claim"
                        :can-pick="!ctx.shareToken"
                        :busy="busy === c.id"
                        :candidates="candidates.get(c.id) ?? null"
                        :manual-check="checks.get(c.id) ?? null"
                        v-on="handlers(c)"
                    />
                </ul>
            </template>
        </div>
    </div>
</template>
