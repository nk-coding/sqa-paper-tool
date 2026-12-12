<script setup lang="ts">
/**
 * "This paper was already uploaded — use it?": the paper the reuse lookup found
 * (never where it came from), with "Use it" (link the existing PDF + analysis)
 * and "Add anyway".
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { authorShort } from "@/lib/paper";
import MetaParts from "./MetaParts.vue";
import RelatedStatePill from "./RelatedStatePill.vue";
import type { ReuseChoice, ReusePromptState } from "./useAddPaper";

const props = defineProps<{ prompt: ReusePromptState | null }>();
const emit = defineEmits<{ choose: [c: ReuseChoice] }>();
const { t } = useI18n();

const open = computed({
    get: () => !!props.prompt,
    set: (v) => {
        if (!v) emit("choose", "cancel");
    },
});
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="sm:max-w-lg" data-reuse-prompt>
            <DialogHeader>
                <DialogTitle>{{ t("library.reuse.title") }}</DialogTitle>
                <DialogDescription>{{ t("library.reuse.description") }}</DialogDescription>
            </DialogHeader>
            <div v-if="prompt" class="rounded-md border px-3 py-2">
                <div class="flex items-start gap-2">
                    <p class="min-w-0 flex-1 text-sm font-medium">{{ prompt.paper.title || prompt.input }}</p>
                    <RelatedStatePill :state="prompt.paper.state" />
                </div>
                <p class="text-xs text-muted-foreground">
                    <MetaParts
                        :parts="[
                            { text: authorShort(prompt.paper.authors) },
                            { text: prompt.paper.year },
                            { text: prompt.paper.doi || (prompt.paper.arxiv_id && `arXiv:${prompt.paper.arxiv_id}`), mono: true },
                        ]"
                    />
                </p>
            </div>
            <DialogFooter>
                <Button variant="ghost" @click="emit('choose', 'cancel')">{{ t("shell.common.cancel") }}</Button>
                <Button variant="outline" @click="emit('choose', 'anyway')">{{ t("library.reuse.anyway") }}</Button>
                <Button autofocus @click="emit('choose', 'reuse')">{{ t("library.reuse.use") }}</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
