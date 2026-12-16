<script setup lang="ts">
/**
 * Word count of the compile target (texcount), counted each time the dialog opens. Opened from the
 * Compile button's menu (*Word count…*), not shown in the top bar (ADR 5 §7).
 */
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { errorText } from "@/lib/api";
import type { WordCount } from "@/lib/writing/types";
import { useSession } from "./inject";

const open = defineModel<boolean>("open", { default: false });
const { t, n } = useI18n();
const session = useSession();
const count = ref<WordCount | null>(null);
const error = ref<string | null>(null);
const loading = ref(false);

async function load() {
    loading.value = true;
    error.value = null;
    try {
        count.value = await session.api.wordcount(session.builds.target.value);
    } catch (err) {
        error.value = errorText(err);
    } finally {
        loading.value = false;
    }
}
watch(open, (o) => o && void load(), { immediate: true });

const ROWS = ["headers", "captions", "math_inline", "math_display"] as const;
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-xs" data-testid="word-count">
            <DialogHeader>
                <DialogTitle>{{ t("editor.words.title") }}</DialogTitle>
                <DialogDescription class="truncate font-mono text-xs">{{ session.builds.target.value }}</DialogDescription>
            </DialogHeader>
            <p v-if="loading && !count" class="text-sm text-muted-foreground">{{ t("shell.common.loading") }}</p>
            <p v-else-if="error" class="text-sm text-destructive">{{ error }}</p>
            <dl v-else-if="count" class="grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 text-sm">
                <dt class="font-medium">{{ t("editor.words.words") }}</dt>
                <dd class="text-right font-medium tabular-nums">{{ n(count.words) }}</dd>
                <template v-for="k in ROWS" :key="k">
                    <dt class="text-muted-foreground">{{ t(`editor.words.${k}`) }}</dt>
                    <dd class="text-right tabular-nums">{{ n(count[k] ?? 0) }}</dd>
                </template>
            </dl>
        </DialogContent>
    </Dialog>
</template>
