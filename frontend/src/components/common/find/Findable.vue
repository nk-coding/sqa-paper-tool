<script setup lang="ts">
/**
 * A find-in-page scope: wraps a viewer's content (a web page's text, a report, a paper's structure,
 * an artefact's elements) and gives it Ctrl/Cmd+F with the shared find bar on top. The scope takes
 * the keyboard once clicked or focused (`tabindex="-1"`, so a click on its text focuses it); Ctrl+F
 * elsewhere stays the browser's or its owner's. `active: false` (a hidden tab) turns it off.
 */
import { nextTick, ref, watch } from "vue";
import FindBar from "./FindBar.vue";
import { useFindInPage } from "./useFindInPage";

const props = withDefaults(defineProps<{ active?: boolean }>(), { active: true });
const root = ref<HTMLElement | null>(null);
const bar = ref<InstanceType<typeof FindBar> | null>(null);
const find = useFindInPage(root, () => props.active);
watch(find.focusBar, () => nextTick(() => find.open.value && bar.value?.focus()));
defineExpose({ show: find.show });
</script>

<template>
    <div ref="root" tabindex="-1" class="flex min-h-0 flex-col outline-none" data-findable>
        <FindBar
            v-if="find.open.value"
            ref="bar"
            v-model="find.query.value"
            :count="find.count.value"
            :current="find.current.value"
            @next="find.next"
            @prev="find.prev"
            @close="find.close"
        />
        <slot />
    </div>
</template>
