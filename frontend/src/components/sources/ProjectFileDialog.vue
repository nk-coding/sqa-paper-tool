<script setup lang="ts">
/**
 * "From project file": cite a text file of the project tree as a source (the file stays the editable
 * thing; the source snapshots it when it is cited and before every check). A filter and the files as
 * rows (↑/↓, Enter).
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { FileCode2 } from "@lucide/vue";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useProjectShell } from "@/components/layout/projectShell";
import { errorText } from "@/lib/api";
import { useRowListKeys } from "@/lib/rowList";

const MAX_ROWS = 200;
const props = defineProps<{ action: (path: string) => Promise<void>; cited: string[] }>();
const open = defineModel<boolean>("open", { required: true });
const { t } = useI18n();
const shell = useProjectShell();
const q = ref("");
const busy = ref<string | null>(null);
const error = ref<string | null>(null);
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

watch(open, (o) => {
    if (!o) return;
    q.value = "";
    error.value = null;
});

const files = computed(() => {
    const all = shell?.session.value?.ctx.files.value ?? [];
    const needle = q.value.trim().toLowerCase();
    return all.filter((f) => f.kind === "text" && !f.generated && f.path.toLowerCase().includes(needle))
        .sort((a, b) => a.path.localeCompare(b.path)).slice(0, MAX_ROWS);
});

async function pick(path: string) {
    busy.value = path;
    error.value = null;
    try {
        await props.action(path);
        open.value = false;
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = null;
    }
}
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-lg">
            <DialogHeader>
                <DialogTitle>{{ t("sources.add.fileTitle") }}</DialogTitle>
                <DialogDescription>{{ t("sources.add.fileIntro") }}</DialogDescription>
            </DialogHeader>
            <Input v-model="q" class="h-8 text-xs md:text-xs" :placeholder="t('sources.add.fileFilter')" :aria-label="t('sources.add.fileFilter')" autofocus data-source-file-filter />
            <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
            <div class="max-h-80 min-h-0 overflow-auto rounded-md border">
                <p v-if="!files.length" class="p-3 text-xs text-muted-foreground">{{ t("sources.add.noFiles") }}</p>
                <ul ref="list" class="divide-y divide-border">
                    <li v-for="f in files" :key="f.id">
                        <button
                            type="button"
                            class="row-focus flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs hover:bg-accent/60 disabled:opacity-50"
                            :disabled="!!busy"
                            data-row
                            :data-source-file="f.path"
                            @click="pick(f.path)"
                        >
                            <FileCode2 class="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                            <span class="min-w-0 flex-1 truncate font-mono">{{ f.path }}</span>
                            <span v-if="cited.includes(f.path)" class="shrink-0 text-[11px] text-muted-foreground">{{ t("sources.add.fileCited") }}</span>
                        </button>
                    </li>
                </ul>
            </div>
        </DialogContent>
    </Dialog>
</template>
