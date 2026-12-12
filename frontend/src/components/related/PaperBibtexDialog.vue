<script setup lang="ts">
/**
 * The paper's BibTeX entry, exactly as sqa-refs.bib holds it for this project. Editors change it in a
 * small Monaco editor (Save / Reset to generated / Cancel); parse errors come back with their line and
 * are marked there. A changed key that the manuscript cites needs "rename the citations too" (the
 * server rewrites every `\cite` of it live). A paper cited through a user .bib shows that entry
 * read-only with a link to the file. Viewers and guests only read and copy.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Check, Copy, FileText } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { TooltipHint } from "@/components/ui/tooltip";
import { ApiError, errorText } from "@/lib/api";
import { copyText } from "@/lib/paper";
import BibtexCodeField from "./BibtexCodeField.vue";
import { entryKey, errorLine, renamesCitedKey, type PaperBibtex } from "./bibtexEntry";
import { useRelatedPapers } from "./useRelatedPapers";

const props = defineProps<{ paperId: string | null }>();
const open = defineModel<boolean>("open", { required: true });
const { t } = useI18n();
const { ctx, store } = useRelatedPapers();

const entry = ref<PaperBibtex | null>(null);
const text = ref("");
const error = ref<string | null>(null);
const busy = ref(false);
const rename = ref(false);
const notice = ref<string | null>(null);
const copied = ref(false);

const editable = computed(() => ctx.canEdit.value && !ctx.guest && entry.value?.mode === "managed");
const dirty = computed(() => !!entry.value && text.value !== entry.value.text);
const needsRename = computed(() => editable.value && renamesCitedKey(entry.value, text.value));
const typedKey = computed(() => entryKey(text.value));
const badLine = computed(() => (error.value ? errorLine(error.value) : null));

async function load() {
    const api = ctx.api.value;
    entry.value = null;
    error.value = notice.value = null;
    rename.value = false;
    if (!open.value || !props.paperId || !api) return;
    try {
        show(await api.paperBibtex(props.paperId));
    } catch (err) {
        error.value = errorText(err);
    }
}
watch(() => [open.value, props.paperId] as const, load, { immediate: true });
watch(text, () => {
    if (!busy.value) error.value = null; // the marked line no longer matches what is typed
});

function show(next: PaperBibtex) {
    entry.value = next;
    text.value = next.text;
    error.value = null;
    rename.value = false;
}

async function run(action: () => Promise<PaperBibtex>) {
    busy.value = true;
    notice.value = null;
    try {
        const saved = await action();
        show(saved);
        notice.value = saved.renamed_in?.length ? t("library.bibtex.renamedIn", { files: saved.renamed_in.join(", ") }) : t("library.bibtex.saved");
        if (props.paperId) store.upsert(await ctx.api.value!.get(props.paperId));
    } catch (err) {
        error.value = errorText(err);
        if (err instanceof ApiError && err.code === "key_cited" && entry.value) entry.value = { ...entry.value, cited: true };
    } finally {
        busy.value = false;
    }
}
const save = () => run(() => ctx.api.value!.savePaperBibtex(props.paperId!, text.value, needsRename.value && rename.value));
const reset = () => run(() => ctx.api.value!.resetPaperBibtex(props.paperId!));

async function copy() {
    copied.value = await copyText(text.value);
    window.setTimeout(() => (copied.value = false), 1500);
}
async function openUserFile() {
    if (!entry.value) return;
    open.value = false;
    await ctx.openFile(entry.value.bib_path, entry.value.line ?? undefined);
}
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="sm:max-w-2xl" data-paper-bibtex>
            <DialogHeader>
                <DialogTitle>{{ t("library.bibtex.title") }}</DialogTitle>
                <DialogDescription>{{ entry?.mode === "user" ? t("library.bibtex.descriptionUser") : t("library.bibtex.descriptionManaged") }}</DialogDescription>
            </DialogHeader>
            <p v-if="!entry" class="text-xs" :class="error ? 'text-destructive' : 'text-muted-foreground'">{{ error ?? t("shell.common.loading") }}</p>
            <template v-else>
                <div class="flex min-w-0 items-center gap-2 text-xs">
                    <span v-if="entry.mode === 'managed'" class="shrink-0 rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground" data-bibtex-state>
                        {{ entry.overridden ? t("library.bibtex.overridden") : t("library.bibtex.generated") }}
                    </span>
                    <span class="truncate font-mono text-muted-foreground">{{ entry.mode === "user" ? entry.bib_path : "sqa-refs.bib" }}</span>
                    <TooltipButton variant="ghost" size="icon-xs" class="ml-auto" :tooltip="copied ? t('shell.common.copied') : t('shell.common.copy')" data-bibtex-copy @click="copy">
                        <Check v-if="copied" class="size-3.5" /><Copy v-else class="size-3.5" />
                    </TooltipButton>
                </div>
                <div v-if="entry.mode === 'user'" class="flex items-center gap-3 rounded-md bg-muted px-3 py-2 text-xs">
                    <span class="min-w-0 flex-1">{{ t("library.bibtex.userNote", { path: entry.bib_path, line: entry.line ?? 1 }) }}</span>
                    <Button size="sm" variant="outline" class="h-7 shrink-0 text-xs" data-bibtex-open-file @click="openUserFile">
                        <FileText class="size-3.5" />{{ t("library.bibtex.openFile") }}
                    </Button>
                </div>
                <BibtexCodeField v-model="text" :read-only="!editable || busy" :error-line="badLine" :error-text="error" />
                <p v-if="error" class="text-xs text-destructive" data-bibtex-error>{{ error }}</p>
                <label v-if="needsRename" class="flex items-start gap-2 rounded-md bg-accent-amber/15 px-3 py-2 text-xs" data-bibtex-rename>
                    <Checkbox :model-value="rename" class="mt-px" @update:model-value="(v) => (rename = v === true)" />
                    <span>{{ t("library.bibtex.renameCitations", { old: entry.key, key: typedKey ?? "" }) }}</span>
                </label>
                <p v-else-if="notice" class="text-xs text-muted-foreground">{{ notice }}</p>
            </template>
            <DialogFooter>
                <TooltipHint v-if="editable && entry?.overridden" :text="t('library.bibtex.resetHint')">
                    <Button variant="ghost" class="sm:mr-auto" :disabled="busy" data-bibtex-reset @click="reset">{{ t("library.bibtex.reset") }}</Button>
                </TooltipHint>
                <Button variant="outline" @click="open = false">{{ editable ? t("shell.common.cancel") : t("shell.common.close") }}</Button>
                <Button v-if="editable" :disabled="busy || !dirty || (needsRename && !rename)" data-bibtex-save @click="save">{{ t("shell.common.save") }}</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
