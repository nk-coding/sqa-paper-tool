<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronRight, LoaderCircle, ShieldCheck } from "@lucide/vue";
import type { Verification } from "@/lib/chatTypes";
import StepRow from "./StepRow.vue";

/** "Citations checked": a second model judged every citing sentence against its source. */
const props = defineProps<{ verification: Verification; last?: boolean }>();
const emit = defineEmits<{ cite: [no: number] }>();
const { t } = useI18n();
const open = ref(false);

const claims = computed(() => props.verification.claims ?? []);
const counts = computed(() => {
    const c = { supported: 0, partial: 0, unsupported: 0, unchecked: 0 };
    for (const x of claims.value) c[x.verdict ?? "unchecked"]++;
    return c;
});
const VERDICT_CLASS = {
    supported: "text-house-in",
    partial: "text-accent-amber",
    unsupported: "text-destructive",
} as const;
</script>

<template>
    <StepRow :last="last" :expanded="open">
        <template #icon>
            <LoaderCircle v-if="verification.status === 'active'" class="size-3.5 animate-spin text-primary" />
            <ShieldCheck v-else class="size-3.5 text-muted-foreground" />
        </template>
        <div class="px-1.5 py-1 text-xs">
            <button
                type="button"
                class="flex w-full min-w-0 items-center gap-1.5 text-left"
                :disabled="verification.status === 'active'"
                @click="open = !open"
            >
                <span class="font-medium">
                    {{ verification.status === "active" ? t("chat.verify.running", { n: verification.count ?? 0 }) : t("chat.verify.done") }}
                </span>
                <span v-if="verification.status === 'done'" class="flex gap-2 text-muted-foreground tabular-nums">
                    <span v-if="counts.supported">{{ t("chat.verify.supported", { n: counts.supported }) }}</span>
                    <span v-if="counts.partial" class="text-accent-amber">{{ t("chat.verify.partial", { n: counts.partial }) }}</span>
                    <span v-if="counts.unsupported" class="text-destructive">{{ t("chat.verify.unsupported", { n: counts.unsupported }) }}</span>
                    <span v-if="counts.unchecked">{{ t("chat.verify.unchecked", { n: counts.unchecked }) }}</span>
                </span>
                <ChevronRight v-if="claims.length" class="ml-auto size-3.5 shrink-0 transition-transform" :class="open && 'rotate-90'" />
            </button>
            <ul v-if="open" class="mt-1 divide-y divide-border">
                <li v-for="c in claims" :key="c.id" class="py-1.5">
                    <p class="leading-snug" :class="c.verdict === 'unsupported' && 'line-through decoration-destructive/60'">{{ c.sentence }}</p>
                    <p class="mt-0.5 flex flex-wrap items-center gap-x-2 text-[11px] text-muted-foreground">
                        <span :class="c.verdict ? VERDICT_CLASS[c.verdict] : ''" class="font-medium">
                            {{ t(`chat.verify.verdict.${c.verdict ?? "unchecked"}`) }}
                        </span>
                        <button
                            v-for="s in c.sources ?? []"
                            :key="s.no"
                            type="button"
                            class="rounded bg-primary/10 px-1 text-primary hover:bg-primary/20"
                            @click="emit('cite', s.no)"
                        >[{{ s.no }}]</button>
                        <span v-if="c.reason">{{ c.reason }}</span>
                    </p>
                </li>
            </ul>
        </div>
    </StepRow>
</template>
