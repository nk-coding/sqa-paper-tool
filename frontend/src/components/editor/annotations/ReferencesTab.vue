<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Input } from "@/components/ui/input";
import { citeCommand } from "@/lib/annotations/display";
import type { BibEntry, UnresolvedKey } from "@/lib/annotations/types";
import { copyText } from "@/lib/paper";
import type { Paper } from "@/types";
import BibRow from "./parts/BibRow.vue";
import PanelBar from "./parts/PanelBar.vue";
import UnresolvedRow from "./parts/UnresolvedRow.vue";
import { useAnnotations } from "./useAnnotations";

/**
 * References of the project (a tab of Related work): `\cite` keys nothing resolves — with a
 * quick fix (a paper of the project keeps the cited key, or an identifier is registered and
 * added) — the managed keys (one per project paper, generated `sqa-refs.bib`), and entries of
 * the user's own .bib files with how they matched the project's papers.
 */
const { ctx, store, rights, notice, busy, onEvents, run } = useAnnotations();
const { t } = useI18n();

const bib = ref<BibEntry[]>([]);
const unresolved = ref<UnresolvedKey[]>([]);
const filter = ref("");
const copied = ref<string | null>(null);

const matches = (e: BibEntry) => {
    const q = filter.value.trim().toLowerCase();
    return !q || e.key.toLowerCase().includes(q) || (e.title ?? "").toLowerCase().includes(q);
};
const managed = computed(() => bib.value.filter((e) => e.source === "managed" && matches(e)));
const userBib = computed(() => bib.value.filter((e) => e.source === "user" && matches(e)));

async function load() {
    await run("load", async () => {
        const refs = store.api().refs;
        [bib.value, unresolved.value] = await Promise.all([refs.bib(), refs.unresolved()]);
    });
}
onMounted(load);
onEvents(["refs", "files", "papers"], () => void load());

async function act(key: string, fn: () => Promise<unknown>) {
    await run(key, fn);
    await load();
}
const addPaper = (key: string, p: Paper) => act(key, () => store.api().refs.add({ paper_id: p.id, key }));
const register = (key: string, identifier: string) => act(key, () => store.api().refs.add({ identifier, key }));

async function copy(e: BibEntry) {
    if (await copyText(citeCommand([e.key]))) copied.value = e.key;
}
/** Insert at the cursor of the active editor (only offered while one is open). */
function insert(e: BibEntry) {
    const editor = ctx.getEditor();
    const sel = editor?.getSelection();
    if (!editor || !sel) return;
    editor.executeEdits("references", [{ range: sel, text: citeCommand([e.key]), forceMoveMarkers: true }]);
    editor.focus();
}
const canInsert = computed(() => rights.value.edit && !!ctx.activeFileId.value);
const SECTION = "border-y border-border bg-panel-header px-3 py-1 text-[11px] font-medium text-muted-foreground";
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-references-tab>
        <PanelBar>
            <Input v-model="filter" class="h-7 max-w-80 text-xs md:text-xs" :placeholder="t('annotations.refs.filter')" />
        </PanelBar>
        <p v-if="notice" class="px-3 py-1 text-xs text-destructive">{{ notice }}</p>
        <p v-if="copied" class="px-3 py-1 text-xs text-muted-foreground">{{ t("annotations.refs.copied", { cite: citeCommand([copied]) }) }}</p>
        <div class="min-h-0 flex-1 overflow-y-auto">
            <p :class="SECTION">{{ t("annotations.refs.unresolved", { n: unresolved.length }) }}</p>
            <ul class="divide-y divide-border">
                <UnresolvedRow
                    v-for="u in unresolved"
                    :key="u.key"
                    :entry="u"
                    :can-fix="rights.edit && !ctx.shareToken"
                    :busy="busy === u.key"
                    @open="(path, line) => ctx.openPath(path, { line }, { pdf: true })"
                    @add-paper="(p) => addPaper(u.key, p)"
                    @register="(id) => register(u.key, id)"
                />
            </ul>

            <p :class="SECTION">{{ t("annotations.refs.managed", { n: managed.length }) }}</p>
            <p v-if="!managed.length" class="px-3 py-2 text-xs text-muted-foreground">{{ t("annotations.refs.managedEmpty") }}</p>
            <ul class="divide-y divide-border">
                <BibRow v-for="e in managed" :key="e.key" :entry="e" :can-insert="canInsert" @copy="copy(e)" @insert="insert(e)" />
            </ul>

            <template v-if="userBib.length">
                <p :class="SECTION">{{ t("annotations.refs.userBib", { n: userBib.length }) }}</p>
                <ul class="divide-y divide-border">
                    <BibRow v-for="e in userBib" :key="e.key" :entry="e" :can-insert="canInsert" @copy="copy(e)" @insert="insert(e)" />
                </ul>
            </template>
        </div>
    </div>
</template>
