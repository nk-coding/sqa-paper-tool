<script setup lang="ts">
/**
 * What a new project starts from, as rows: the LaTeX templates (name, class, short description)
 * and — when creating a project — "related work only" (no manuscript; one can be added later).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { PROJECT_TEMPLATES, type ProjectStart } from "@/lib/writing/types";

const props = defineProps<{ withRelated?: boolean }>();
const model = defineModel<ProjectStart>({ required: true });
const { t } = useI18n();
const options = computed<ProjectStart[]>(() => (props.withRelated ? [...PROJECT_TEMPLATES, "related"] : PROJECT_TEMPLATES));
</script>

<template>
    <RadioGroup v-model="model" class="gap-0 divide-y divide-border rounded-md border" :aria-label="t('editor.projects.templateLabel')">
        <label
            v-for="tpl in options"
            :key="tpl"
            class="flex cursor-pointer items-start gap-2.5 px-3 py-2 hover:bg-accent/60"
            :class="model === tpl ? 'bg-accent/60' : ''"
            :data-template="tpl"
        >
            <RadioGroupItem :value="tpl" class="mt-0.5" />
            <span class="min-w-0 flex-1">
                <span class="block text-sm font-medium">{{ t(`editor.projects.template.${tpl}`) }}</span>
                <span class="block text-xs text-muted-foreground">{{ t(`editor.projects.templateHint.${tpl}`) }}</span>
            </span>
        </label>
    </RadioGroup>
</template>
