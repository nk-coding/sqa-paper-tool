<script setup lang="ts">
/** The fixed tag palette as swatches, one radio group (RadioGroup of the ui kit, drawn as dots). */
import { useI18n } from "vue-i18n";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { TAG_COLOURS, TAG_DOT, type TagColour } from "@/lib/projectTags";

const colour = defineModel<TagColour>({ required: true });
const { t } = useI18n();

function choose(value: unknown) {
    if (TAG_COLOURS.includes(value as TagColour)) colour.value = value as TagColour;
}
</script>

<template>
    <RadioGroup :model-value="colour" class="flex items-center gap-0.5" orientation="horizontal" :aria-label="t('editor.projects.tags.colour')" @update:model-value="choose">
        <RadioGroupItem
            v-for="c in TAG_COLOURS"
            :key="c"
            :value="c"
            :aria-label="t(`editor.projects.tags.colours.${c}`)"
            :data-colour="c"
            class="grid size-5 place-items-center rounded-full border-transparent shadow-none hover:border-border data-[state=checked]:border-ring"
        >
            <span class="size-2.5 rounded-full" :class="TAG_DOT[c]" />
        </RadioGroupItem>
    </RadioGroup>
</template>
