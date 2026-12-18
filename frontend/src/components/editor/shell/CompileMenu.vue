<script setup lang="ts">
/**
 * Compile button (Ctrl/Cmd+S, Ctrl/Cmd+Enter) with a menu: the compile target (the main file or another
 * root document, a choice of this browser), the word count of that target (a dialog, ADR 5 §7), and
 * for editors auto-compile and the way to the project settings (engine, main file, spell check —
 * shared by all members). `compact`: the button without its label (a narrow top bar).
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { Check, ChevronDown, LoaderCircle, Play, Settings2, WholeWord } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import {
    DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { TooltipHint } from "@/components/ui/tooltip";
import { PROJECT_SETTINGS_QUERY, withDialog } from "@/components/settings/dialogQuery";
import type { CompileTarget } from "@/lib/writing/types";
import { useSession } from "./inject";
import WordCountDialog from "./WordCountDialog.vue";

defineProps<{ compact?: boolean }>();
const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const session = useSession();
const { builds, ctx } = session;
const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
const shortcut = isMac ? "⌘S / ⌘↵" : "Ctrl+S / Ctrl+Enter";

/** Root documents, loaded when the menu opens (the server detects `\documentclass`). */
const targets = ref<CompileTarget[]>([]);
const wordsOpen = ref(false);
async function loadTargets(open: boolean) {
    if (!open) return;
    try {
        targets.value = await session.api.compileTargets();
    } catch {
        targets.value = [{ path: ctx.mainPath.value, main: true }];
    }
}

function choose(target: CompileTarget) {
    session.chosenTarget.value = target.main ? null : target.path;
}

function openSettings() {
    void router.replace({ query: withDialog(route.query, PROJECT_SETTINGS_QUERY, "manuscript") });
}
</script>

<template>
    <div class="flex items-center">
        <TooltipHint :text="t('editor.build.compileHint', { keys: shortcut })" side="bottom">
            <Button
                size="sm"
                class="h-7 rounded-r-none text-xs"
                :disabled="builds.compiling.value"
                :aria-label="compact ? t('editor.build.compile') : undefined"
                @click="ctx.compile()"
            >
                <LoaderCircle v-if="builds.compiling.value" class="size-3.5 animate-spin" />
                <Play v-else class="size-3.5" />
                <template v-if="!compact">{{ builds.compiling.value ? t("editor.build.compiling") : t("editor.build.compile") }}</template>
            </Button>
        </TooltipHint>
        <DropdownMenu @update:open="loadTargets">
            <DropdownMenuTrigger as-child>
                <Button size="sm" class="h-7 rounded-l-none border-l border-primary-foreground/20 px-1.5" :aria-label="t('editor.build.options')">
                    <ChevronDown class="size-3.5" />
                </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" class="w-60">
                <DropdownMenuLabel class="text-xs font-normal text-muted-foreground">{{ t("editor.build.target") }}</DropdownMenuLabel>
                <DropdownMenuItem v-for="target in targets" :key="target.path" data-testid="compile-target" @select="choose(target)">
                    <Check class="size-3.5 shrink-0" :class="target.path === builds.target.value ? '' : 'invisible'" />
                    <span class="truncate">{{ target.path }}</span>
                    <span v-if="target.main" class="ml-auto shrink-0 text-[11px] text-muted-foreground">{{ t("editor.build.mainTarget") }}</span>
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem data-testid="word-count-item" @select="wordsOpen = true">
                    <WholeWord class="size-3.5" />
                    {{ t("editor.words.open") }}
                </DropdownMenuItem>
                <template v-if="ctx.canEdit.value">
                    <DropdownMenuSeparator />
                    <DropdownMenuItem @select.prevent="session.autoCompile.value = !session.autoCompile.value">
                        <Check class="size-3.5" :class="session.autoCompile.value ? '' : 'invisible'" />
                        {{ t("editor.build.autoCompile") }}
                    </DropdownMenuItem>
                </template>
                <template v-if="ctx.canEdit.value && !ctx.shareToken">
                    <DropdownMenuSeparator />
                    <DropdownMenuItem @select="openSettings">
                        <Settings2 class="size-3.5" />
                        {{ t("editor.build.settings") }}
                    </DropdownMenuItem>
                </template>
            </DropdownMenuContent>
        </DropdownMenu>
        <WordCountDialog v-model:open="wordsOpen" />
    </div>
</template>
