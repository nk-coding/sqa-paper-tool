<script setup lang="ts">
/**
 * Side panel of the rail's Related work section, the project's ONE paper list (Zotero /
 * VS Code style): the add field (DOI / arXiv id / URL / title, PDF upload, BibTeX import)
 * behind the reuse prompt, PDFs dropped anywhere on the panel, then the list with filter
 * and state pills (RelatedSidebar). The main area shows the selected paper, or the
 * overview (search in the papers, claims, references) when none is selected.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import FileDrop from "@/components/common/FileDrop.vue";
import BibtexImportDialog from "@/components/related/BibtexImportDialog.vue";
import AddPaperBar from "@/components/related/AddPaperBar.vue";
import RelatedSidebar from "@/components/related/RelatedSidebar.vue";
import ReusePrompt from "@/components/related/ReusePrompt.vue";
import { useAddPaper } from "@/components/related/useAddPaper";
import { useRelatedPapers } from "@/components/related/useRelatedPapers";
import { sortDropped } from "@/components/related/droppedFiles";
import { importedEntries, type BibtexImportCounts } from "@/lib/relatedApi";
import { BarItem } from "@/components/layout/bar";
import { useViewport } from "@/lib/viewport";
import PanelHeader from "./PanelHeader.vue";

const { t } = useI18n();
const { ctx, store } = useRelatedPapers();
const adder = useAddPaper({ api: () => ctx.api.value, papers: () => store.papers, added: (r) => store.upsert(r.paper) });
const bibtexOpen = ref(false);
/** The text of a .bib dropped on the panel: the import opens with it previewed. */
const bibtexDropped = ref<string | null>(null);
async function dropped(files: File[]) {
    const { pdfs, bib } = sortDropped(files);
    if (bib) {
        bibtexDropped.value = await bib.text();
        bibtexOpen.value = true;
    }
    if (pdfs.length) await adder.addFiles(pdfs);
}
function openBibtex() {
    bibtexDropped.value = null;
    bibtexOpen.value = true;
}
/** The count; a phone shows it in the screen's top bar instead (MobileScreen). */
const { phone } = useViewport();
const count = computed(() => t("library.count", { n: store.papers.length }, store.papers.length));

async function addText(text: string, done: (ok: boolean) => void) {
    done(await adder.addText(text));
}
function imported(counts: BibtexImportCounts) {
    adder.notice.value = t("library.add.imported", { n: importedEntries(counts) });
    void store.refresh();
}
</script>

<template>
    <FileDrop :label="t('library.add.drop')" :disabled="!ctx.canEdit.value" any-file class="flex h-full min-h-0 flex-col" data-related-panel @files="dropped">
        <PanelHeader :title="t('shell.project.related')">
            <BarItem v-if="!phone" :priority="10" hideable><span class="mr-1 text-[11px] text-muted-foreground tabular-nums">{{ count }}</span></BarItem>
        </PanelHeader>
        <div v-if="ctx.canEdit.value" class="shrink-0 space-y-1 px-2 pt-2" data-related-panel-add>
            <AddPaperBar :busy="adder.busy.value" @add="addText" @files="adder.addFiles" @bibtex="openBibtex" />
            <p v-if="adder.error.value" class="text-[11px] text-destructive">{{ adder.error.value }}</p>
            <p v-else-if="adder.notice.value" class="text-[11px] text-muted-foreground" data-add-notice>{{ adder.notice.value }}</p>
        </div>
        <RelatedSidebar class="min-h-0 flex-1" />
        <ReusePrompt :prompt="adder.prompt.value" @choose="adder.choose" />
        <BibtexImportDialog v-if="ctx.api.value && ctx.canEdit.value" v-model:open="bibtexOpen" :api="ctx.api.value" :initial="bibtexDropped" @imported="imported" />
    </FileDrop>
</template>
