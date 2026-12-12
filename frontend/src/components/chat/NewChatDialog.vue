<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { paperTitle } from "@/lib/paper";
import { relatedState } from "@/lib/relatedApi";
import type { ProjectPaper } from "@/types";

/**
 * A chat's scope inside the project: all of its related work, or a
 * hand-picked set of its papers. The agent only reads papers in scope.
 */
const open = defineModel<boolean>("open", { required: true });
const props = defineProps<{ papers: ProjectPaper[]; presetPapers?: string[] }>();
const emit = defineEmits<{ create: [scope: { paper_ids?: string[] }] }>();
const { t } = useI18n();

const mode = ref<"all" | "papers">("all");
const query = ref("");
const picked = ref<Set<string>>(new Set());

watch(open, (v) => {
    if (!v) return;
    picked.value = new Set(props.presetPapers ?? []);
    mode.value = picked.value.size ? "papers" : "all";
}, { immediate: true });

const ready = computed(() => props.papers.filter((p) => relatedState(p.state) === "ready"));
const results = computed(() => {
    const q = query.value.trim().toLowerCase();
    return ready.value.filter((p) => !q || [p.title, p.ref, p.key].some((s) => s?.toLowerCase().includes(q)));
});
function toggle(p: ProjectPaper) {
    const next = new Set(picked.value);
    if (next.has(p.id)) next.delete(p.id);
    else next.add(p.id);
    picked.value = next;
}
const valid = computed(() => (mode.value === "all" ? ready.value.length > 0 : picked.value.size > 0));

function submit() {
    if (!valid.value) return;
    emit("create", mode.value === "all" ? {} : { paper_ids: [...picked.value] });
    open.value = false;
}
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="sm:max-w-lg">
            <DialogHeader>
                <DialogTitle>{{ t("chat.scope.title") }}</DialogTitle>
                <DialogDescription>{{ t("chat.scope.description") }}</DialogDescription>
            </DialogHeader>
            <div class="flex gap-1 text-xs">
                <Button size="sm" :variant="mode === 'all' ? 'default' : 'outline'" @click="mode = 'all'">{{ t("chat.scope.all", { n: ready.length }) }}</Button>
                <Button size="sm" :variant="mode === 'papers' ? 'default' : 'outline'" @click="mode = 'papers'">{{ t("chat.scope.papers") }}</Button>
            </div>
            <p v-if="!ready.length" class="text-xs text-muted-foreground">{{ t("chat.scope.noPapers") }}</p>
            <div v-else-if="mode === 'papers'" class="space-y-2">
                <Input v-model="query" :placeholder="t('chat.scope.search')" />
                <div class="max-h-60 divide-y divide-border overflow-y-auto rounded-md border">
                    <label v-for="p in results" :key="p.id" class="flex cursor-pointer items-center gap-2 px-3 py-1.5 text-xs hover:bg-accent">
                        <input type="checkbox" :checked="picked.has(p.id)" class="accent-primary" @change="toggle(p)" />
                        <span class="shrink-0 font-mono text-muted-foreground">{{ p.key || p.ref }}</span>
                        <span class="truncate">{{ paperTitle(p) }}</span>
                    </label>
                </div>
                <p class="text-xs text-muted-foreground">{{ t("chat.scope.picked", { n: picked.size }) }}</p>
            </div>
            <DialogFooter>
                <Button variant="outline" @click="open = false">{{ t("shell.common.cancel") }}</Button>
                <Button :disabled="!valid" @click="submit">{{ t("chat.scope.start") }}</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
