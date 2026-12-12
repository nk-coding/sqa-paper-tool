<script setup lang="ts">
/**
 * Toolbar button with a small popover of math symbols (Greek letters, operators, relations,
 * arrows, misc). A click inserts the command at the cursor of the LaTeX file's Monaco editor (`$…$` around it
 * outside math). Without a `fileId` it follows the active file; renders nothing for files
 * that are not LaTeX documents.
 */
import { computed, inject, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Sigma } from "@lucide/vue";

import { EDITOR_CTX } from "@/components/editor/context";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

import { SYMBOL_GROUPS, type MathSymbol, type SymbolGroup } from "./data/symbols";
import { insertSymbol } from "./symbols";

const props = defineProps<{ fileId?: string | null }>();
const ctx = inject(EDITOR_CTX)!;
const { t } = useI18n();

const id = computed(() => props.fileId ?? ctx.activeFileId.value);
const file = computed(() => ctx.files.value.find((f) => f.id === id.value) ?? null);
const available = computed(() => !!file.value && /\.(tex|ltx)$/i.test(file.value.path));
const disabled = computed(() => !ctx.canEdit.value || !!file.value?.generated);

const groupId = ref<SymbolGroup["id"]>("greek");
const group = computed(() => SYMBOL_GROUPS.find((g) => g.id === groupId.value)!);
const focused = ref<MathSymbol | null>(null);

function pick(symbol: MathSymbol): void {
    const editor = id.value ? ctx.getEditor(id.value) : null;
    if (editor) insertSymbol(editor, symbol);
}

/** Closing hands the focus back to the editor instead of the toolbar button. */
function returnFocus(event: Event): void {
    const editor = id.value ? ctx.getEditor(id.value) : null;
    if (!editor) return;
    event.preventDefault();
    editor.focus();
}
</script>

<template>
    <Popover v-if="available">
        <Tooltip>
            <TooltipTrigger as-child>
                <PopoverTrigger as-child>
                    <Button
                        variant="ghost"
                        size="sm"
                        class="h-7 px-2"
                        :disabled="disabled"
                        :aria-label="t('latex.symbols.button')"
                        data-testid="symbol-palette"
                    >
                        <Sigma class="size-3.5" />
                    </Button>
                </PopoverTrigger>
            </TooltipTrigger>
            <TooltipContent side="bottom">{{ t("latex.symbols.button") }}</TooltipContent>
        </Tooltip>
        <PopoverContent align="end" class="w-80 p-2" @close-auto-focus="returnFocus">
            <div role="tablist" class="mb-2 flex flex-wrap gap-1">
                <button
                    v-for="g in SYMBOL_GROUPS"
                    :key="g.id"
                    type="button"
                    role="tab"
                    :aria-selected="g.id === groupId"
                    class="rounded-full px-2 py-0.5 text-[11px] outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                    :class="g.id === groupId ? 'bg-secondary text-secondary-foreground' : 'text-muted-foreground hover:bg-muted'"
                    @click="groupId = g.id"
                >
                    {{ t(`latex.symbols.groups.${g.id}`) }}
                </button>
            </div>
            <div role="tabpanel" class="grid grid-cols-8 gap-0.5" @mouseleave="focused = null">
                <button
                    v-for="s in group.symbols"
                    :key="s.cmd"
                    type="button"
                    :aria-label="s.cmd"
                    class="flex h-8 items-center justify-center rounded-md font-serif text-base outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
                    @mouseenter="focused = s"
                    @focus="focused = s"
                    @click="pick(s)"
                >
                    {{ s.glyph }}
                </button>
            </div>
            <p class="mt-2 truncate border-t pt-1.5 font-mono text-[11px] text-muted-foreground">
                {{ focused ? (focused.snippet ?? focused.cmd).replace(/\$\{([^}]*)\}/g, "$1") : t("latex.symbols.hint") }}
            </p>
        </PopoverContent>
    </Popover>
</template>
