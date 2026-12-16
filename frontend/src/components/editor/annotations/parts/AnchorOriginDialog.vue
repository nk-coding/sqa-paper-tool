<script setup lang="ts">
/**
 * The file a comment or claim was first written about, as its git snapshot of that moment had it: a
 * read-only editor (syntax highlighting, wrapped lines) as tall as the file, at most 70% of the window,
 * the passage marked and scrolled into view
 * (docs/guide/writing-review.md).
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { languageOf } from "@/components/editor/monaco/options";
import MonacoText from "@/components/sources/MonacoText.vue";
import "@/components/sources/sources.css"; // the marks MonacoText draws; outside a source view no registry loads them
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ApiError, errorText } from "@/lib/api";
import { originView } from "@/lib/annotations/origin";
import { useAnnotationsStore } from "@/lib/annotations/store";
import type { Anchor, AnchorOrigin } from "@/lib/annotations/types";
import { formatDateTime } from "@/lib/format";

const props = defineProps<{ anchor: Anchor }>();
const open = defineModel<boolean>("open", { default: false });
const { t, locale } = useI18n();
const store = useAnnotationsStore();
const origin = ref<AnchorOrigin | null>(null);
const error = ref<string | null>(null);
const loading = ref(false);
const height = ref(0); // the editor's content height, 0 until it is drawn
const view = computed(() => (origin.value ? originView(origin.value) : null));

async function load() {
    loading.value = true;
    error.value = null;
    try {
        origin.value = await store.api().anchors.origin(props.anchor.id);
    } catch (err) {
        origin.value = null;
        error.value = err instanceof ApiError && err.code === "not_in_history" ? t("annotations.origin.notInHistory") : errorText(err);
    } finally {
        loading.value = false;
    }
}
watch(open, (o) => o && void load(), { immediate: true });
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="flex flex-col gap-3 overflow-hidden sm:max-w-4xl" :class="view && 'pb-0'" data-testid="anchor-origin">
            <DialogHeader>
                <DialogTitle>{{ t("annotations.origin.title") }}</DialogTitle>
                <DialogDescription v-if="origin" class="font-mono text-xs">
                    {{ t("annotations.origin.snapshot", { path: origin.path, date: formatDateTime(origin.at, locale), sha: origin.sha.slice(0, 8) }) }}
                </DialogDescription>
            </DialogHeader>
            <p v-if="loading && !origin" class="text-sm text-muted-foreground">{{ t("shell.common.loading") }}</p>
            <p v-else-if="error" class="text-sm text-muted-foreground">{{ error }}</p>
            <div
                v-else-if="origin && view"
                class="-mx-6 border-t border-border"
                :style="{ height: height ? `min(${height}px, 70vh)` : '12rem' }"
                data-anchor-origin-text
            >
                <MonacoText :text="view.text" :format="languageOf(origin.path)" :highlight="view.lines" :mark="view.mark" :label="origin.path" @height="height = $event" />
            </div>
        </DialogContent>
    </Dialog>
</template>
