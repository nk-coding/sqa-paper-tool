<script setup lang="ts">
/**
 * The name of one row while it is typed: renaming in place and naming a new file or folder, in
 * the row where it will stand instead of a dialog (ported from mpa-corpus `TreeNameInput`).
 *
 * Only the STEM is selected on open, as a file manager does: typing replaces it and keeps
 * `.tex`. Enter or leaving the field takes the name, Escape gives up; an impossible or taken
 * name turns the field red while it is typed, and leaving with one gives up.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef } from "vue";
import { Input } from "@/components/ui/input";
import { isValidName } from "@/lib/writing/tree";

const props = defineProps<{
    /** The name as it stands; empty for an entry that does not exist yet. */
    name: string;
    /** The names this one may not become: its siblings'. */
    taken: string[];
    /** Whether a path ("sections/intro.tex") may be typed: new entries, not renames. */
    nested?: boolean;
    placeholder?: string;
    label: string;
}>();

const emit = defineEmits<{ submit: [name: string]; cancel: [] }>();

const field = useTemplateRef<InstanceType<typeof Input>>("field");
const el = computed(() => field.value?.el ?? null);
const draft = ref(props.name);
/** Three things end a rename (a key, blur, a press elsewhere) and two can fire on one click. */
let finished = false;
/** Not red before the first keystroke: an empty new row is not yet a mistake. */
const touched = ref(false);

const valid = computed(() => {
    const trimmed = draft.value.trim();
    if (!isValidName(trimmed, props.nested)) return false;
    return trimmed === props.name || !props.taken.includes(trimmed);
});

/** Take the keyboard, and take it again a frame later: a context menu that is still closing
 *  hands the focus back to its trigger (the row), which would leave a field nobody can type in. */
function grab(): void {
    const input = el.value;
    if (!input || finished) return;
    input.focus();
    input.scrollIntoView({ block: "nearest" });
    const dot = props.name.lastIndexOf(".");
    input.setSelectionRange(0, dot > 0 ? dot : props.name.length);
}

onMounted(async () => {
    await nextTick();
    grab();
    requestAnimationFrame(() => {
        if (el.value && document.activeElement !== el.value) grab();
        // Only now, or the press that chose "rename" in the menu would close the field it opened.
        window.addEventListener("pointerdown", onOutside, true);
    });
});

onBeforeUnmount(() => window.removeEventListener("pointerdown", onOutside, true));

function finish(name?: string): void {
    if (finished) return;
    finished = true;
    if (name === undefined) emit("cancel");
    else emit("submit", name);
}

/** Enter, blur and a press elsewhere all decide the same way: a good name is taken, anything
 *  else gives up (a field that refuses to be left traps somebody who only wanted to click on). */
function leave(): void {
    if (valid.value) finish(draft.value.trim());
    else finish();
}

function onOutside(event: PointerEvent): void {
    if (el.value && event.target instanceof Node && el.value.contains(event.target)) return;
    leave();
}

function onEnter(): void {
    if (valid.value) finish(draft.value.trim());
}
</script>

<template>
    <!-- The keys stop here: the tree listens for F2, Delete and the arrows. -->
    <Input
        ref="field"
        v-model="draft"
        type="text"
        spellcheck="false"
        :aria-label="label"
        :aria-invalid="touched && !valid"
        :placeholder="placeholder"
        class="h-5 flex-1 rounded-sm border-ring bg-background px-1 text-xs ring-3 ring-ring/50 shadow-none md:text-xs aria-invalid:ring-destructive/30"
        @input="touched = true"
        @keydown.stop
        @keydown.enter.prevent="onEnter"
        @keydown.esc.prevent="finish()"
        @blur="leave"
        @click.stop
        @dblclick.stop
    />
</template>
