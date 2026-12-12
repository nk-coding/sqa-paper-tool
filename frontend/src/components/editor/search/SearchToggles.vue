<script setup lang="ts">
/** Match case / whole word / regular expression toggles inside a search input (find widget, project search). */
import { useI18n } from "vue-i18n";
import { CaseSensitive, Regex, WholeWord } from "@lucide/vue";
import { Toggle } from "@/components/ui/toggle";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

const { t } = useI18n();
const caseSensitive = defineModel<boolean>("caseSensitive", { required: true });
const wholeWord = defineModel<boolean>("wholeWord", { required: true });
const regexp = defineModel<boolean>("regexp", { required: true });

const toggles = [
    { model: caseSensitive, icon: CaseSensitive, label: "editor.search.matchCase", key: "Alt+C" },
    { model: wholeWord, icon: WholeWord, label: "editor.search.wholeWord", key: "Alt+W" },
    { model: regexp, icon: Regex, label: "editor.search.regex", key: "Alt+R" },
] as const;
</script>

<template>
    <div class="flex items-center gap-0.5">
        <Tooltip v-for="tg in toggles" :key="tg.label">
            <TooltipTrigger as-child>
                <Toggle
                    v-model="tg.model.value"
                    size="sm"
                    class="h-6 min-w-6 rounded-sm px-0"
                    :aria-label="t(tg.label)"
                >
                    <component :is="tg.icon" class="size-3.5" />
                </Toggle>
            </TooltipTrigger>
            <TooltipContent side="bottom">{{ t(tg.label) }} ({{ tg.key }})</TooltipContent>
        </Tooltip>
    </div>
</template>
