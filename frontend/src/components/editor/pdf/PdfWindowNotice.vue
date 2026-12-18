<script setup lang="ts">
/**
 * In the editor's top bar, in place of the layout switch while the PDF is open in a window of its
 * own: says so (a click brings the window to the front where the browser lets it) and offers to
 * show the PDF here again, which closes the window in every editor tab of the project. `compact`:
 * the icons without their words (the hints say them).
 */
import { useI18n } from "vue-i18n";
import { PanelRight, PictureInPicture2 } from "@lucide/vue";
import { TooltipHint } from "@/components/ui/tooltip";
import { useSession } from "../shell/inject";

defineProps<{ compact?: boolean }>();
const { t } = useI18n();
const { pdfWindow } = useSession();
</script>

<template>
    <div class="flex h-7 shrink-0 items-center gap-0.5 rounded-md bg-tab-band p-0.5 text-xs whitespace-nowrap" data-pdf-window-notice>
        <TooltipHint :text="t('editor.pdfWindow.focus')" side="bottom">
            <button type="button" class="flex h-full items-center gap-1 rounded px-2 text-tab-fg-muted transition-colors hover:text-foreground" @click="pdfWindow.focusWindow()">
                <PictureInPicture2 class="size-3.5 shrink-0" aria-hidden="true" />
                <span :class="compact && 'sr-only'">{{ t("editor.pdfWindow.detached") }}</span>
            </button>
        </TooltipHint>
        <TooltipHint :text="t('editor.pdfWindow.showHereHint')" side="bottom">
            <button
                type="button"
                class="flex h-full items-center gap-1 rounded bg-tab-active px-2 font-medium text-foreground shadow-xs"
                data-pdf-window-reattach
                @click="pdfWindow.reattach()"
            >
                <PanelRight class="size-3.5 shrink-0" aria-hidden="true" />
                <span :class="compact && 'sr-only'">{{ t("editor.pdfWindow.showHere") }}</span>
            </button>
        </TooltipHint>
    </div>
</template>
