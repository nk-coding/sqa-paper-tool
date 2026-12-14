<script setup lang="ts">
/**
 * Side panel of the rail's Files section: the file tree above the document outline (resizable).
 * The outline folds away to its header line at the panel's bottom (its title toggles it, dragging it
 * shut does too); kept per project in the editor prefs (`outlineOpen`).
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronRight } from "@lucide/vue";

import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { loadPrefs, savePrefs, splitterSaveId } from "@/lib/writing/prefs";
import OutlinePanel from "../latex/OutlinePanel.vue";
import FileTree from "../tree/FileTree.vue";
import { useCollapsiblePanel } from "./collapsible";
import { useSession } from "./inject";

const session = useSession();
const { t } = useI18n();
const projectId = session.ctx.projectId;
const outlineOpen = ref(loadPrefs(projectId).outlineOpen);

function setOutlineOpen(open: boolean) {
    outlineOpen.value = open;
    savePrefs(projectId, { outlineOpen: open });
}

const outline = useCollapsiblePanel(() => outlineOpen.value, setOutlineOpen);
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col">
        <ResizablePanelGroup direction="vertical" :auto-save-id="splitterSaveId(projectId, 'left')" class="min-h-0 flex-1">
            <ResizablePanel id="tree" :order="1" :default-size="62" :min-size="20" class="flex min-h-0 flex-col">
                <FileTree />
            </ResizablePanel>
            <ResizableHandle v-show="outlineOpen" gap :disabled="!outlineOpen" />
            <ResizablePanel
                id="outline"
                :ref="outline.bind"
                :order="2"
                :default-size="38"
                :min-size="10"
                collapsible
                :collapsed-size="0"
                class="flex min-h-0 flex-col border-t border-border data-[state=collapsed]:invisible"
                @collapse="outline.changed"
                @expand="outline.changed"
            >
                <OutlinePanel @hide="setOutlineOpen(false)" />
            </ResizablePanel>
        </ResizablePanelGroup>
        <button
            v-if="!outlineOpen"
            type="button"
            class="flex h-8 shrink-0 items-center gap-1 border-t border-border bg-panel-header pr-3 pl-1.5 text-left text-xs font-medium"
            aria-expanded="false"
            data-outline-show
            @click="setOutlineOpen(true)"
        >
            <ChevronRight class="size-3.5 shrink-0 text-muted-foreground" />
            <span class="truncate">{{ t("editor.outline") }}</span>
        </button>
    </div>
</template>
