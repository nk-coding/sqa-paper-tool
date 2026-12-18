<script setup lang="ts">
/** A field for a new personal tag with its colour (the least used one preselected); `created` carries it. */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { Plus } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";
import { nextColour, type ProjectTag, type TagColour } from "@/lib/projectTags";
import { tagsApi } from "@/lib/writing/api";
import TagColourPicker from "./TagColourPicker.vue";

const props = defineProps<{ tags: ProjectTag[]; disabled?: boolean }>();
const emit = defineEmits<{ created: [tag: ProjectTag] }>();
const { t } = useI18n();
const name = ref("");
const colour = ref<TagColour>(nextColour(props.tags));
const busy = ref(false);
const error = ref<string | null>(null);

async function create() {
    const text = name.value.trim();
    if (!text || busy.value) return;
    busy.value = true;
    error.value = null;
    try {
        const tag = await tagsApi.create(text, colour.value);
        name.value = "";
        colour.value = nextColour([...props.tags, tag]);
        emit("created", tag);
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <form class="space-y-1.5" data-testid="new-tag-form" @submit.prevent="create">
        <div class="flex items-center gap-1">
            <Input v-model="name" class="h-7 text-xs md:text-xs" maxlength="40" :placeholder="t('editor.projects.tags.newTag')" :aria-label="t('editor.projects.tags.newTag')" />
            <TooltipButton type="submit" variant="ghost" size="icon-sm" class="size-7" :tooltip="t('editor.projects.tags.add')" :disabled="!name.trim() || busy || disabled">
                <Plus class="size-4" />
            </TooltipButton>
        </div>
        <TagColourPicker v-if="name.trim()" v-model="colour" />
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
    </form>
</template>
