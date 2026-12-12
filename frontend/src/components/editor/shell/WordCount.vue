<script setup lang="ts">
/** Word count of the compile target (texcount), loaded when the popover opens. */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { WholeWord } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { errorText } from "@/lib/api";
import type { WordCount } from "@/lib/writing/types";
import { useSession } from "./inject";

const { t, n } = useI18n();
const session = useSession();
const count = ref<WordCount | null>(null);
const error = ref<string | null>(null);
const loading = ref(false);

async function load(open: boolean) {
    if (!open) return;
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

const ROWS = ["headers", "captions", "math_inline", "math_display"] as const;
</script>

<template>
    <Popover @update:open="load">
        <PopoverTrigger as-child>
            <Button variant="ghost" size="sm" class="h-7 text-xs tabular-nums">
                <WholeWord class="size-3.5" />
                {{ count ? t("editor.words.count", { n: n(count.words) }) : t("editor.words.title") }}
            </Button>
        </PopoverTrigger>
        <PopoverContent align="end" class="w-60 p-3 text-xs">
            <p v-if="loading && !count" class="text-muted-foreground">{{ t("shell.common.loading") }}</p>
            <p v-else-if="error" class="text-destructive">{{ error }}</p>
            <dl v-else-if="count" class="grid grid-cols-[1fr_auto] gap-x-3 gap-y-1">
                <dt class="font-medium">{{ t("editor.words.words") }}</dt>
                <dd class="text-right font-medium tabular-nums">{{ n(count.words) }}</dd>
                <template v-for="k in ROWS" :key="k">
                    <dt class="text-muted-foreground">{{ t(`editor.words.${k}`) }}</dt>
                    <dd class="text-right tabular-nums">{{ n(count[k] ?? 0) }}</dd>
                </template>
            </dl>
        </PopoverContent>
    </Popover>
</template>
