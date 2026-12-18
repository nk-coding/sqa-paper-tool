<script setup lang="ts">
/**
 * A cited source of the chat on a phone (ADR 7 §3: citation chips open the evidence sheet): the paper,
 * the item and its page, the quoted passage and the checker's verdict; "Open in the reader" opens the
 * paper in the Literature reader at the item.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { BookOpen } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { focusSource, sourceParts } from "@/components/chat/openSource";
import { useRelated } from "@/components/related/context";
import type { ChatSource, Verdict } from "@/lib/chatTypes";

const props = defineProps<{ source: ChatSource | null; verdict: Verdict | null }>();
const open = defineModel<boolean>("open", { required: true });
const { t } = useI18n();
const router = useRouter();
const ctx = useRelated();
const parts = computed(() => (props.source ? sourceParts(props.source) : null));
const TONE: Record<Verdict, string> = { supported: "text-house-in", partial: "text-accent-amber", unsupported: "text-destructive" };

function read() {
    const src = props.source;
    if (!src?.paper_id) return;
    focusSource(src);
    open.value = false;
    void router.push(ctx.to("paper", { paperId: src.paper_id }, src.key ? { item: src.key } : {}));
}
</script>

<template>
    <Sheet v-model:open="open" :title="source ? `[${source.no}] ${parts?.label || parts?.ref}` : ''">
        <div v-if="source && parts" class="space-y-2 px-4 py-3" data-citation-sheet>
            <p class="text-sm font-medium">{{ source.title || parts.ref }}</p>
            <p class="font-mono text-xs text-muted-foreground">
                {{ parts.ref }}<template v-if="parts.page"> · {{ t("chat.page", { page: parts.page }) }}</template>
            </p>
            <blockquote v-if="source.quote" class="border-l-2 border-border pl-3 text-sm leading-relaxed">{{ source.quote }}</blockquote>
            <p class="text-xs" :class="verdict ? TONE[verdict] : 'text-muted-foreground'">{{ t(`chat.verify.verdict.${verdict ?? "unchecked"}`) }}</p>
        </div>
        <template v-if="source?.paper_id" #footer>
            <div class="px-4 py-2"><Button class="h-11 w-full" data-citation-read @click="read"><BookOpen />{{ t("annotations.claims.openInReader") }}</Button></div>
        </template>
    </Sheet>
</template>
