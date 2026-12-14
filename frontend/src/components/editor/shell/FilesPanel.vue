<script setup lang="ts">
/** Side panel of the rail's Files section: the file tree above the document outline (resizable). */
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { splitterSaveId } from "@/lib/writing/prefs";
import OutlinePanel from "../latex/OutlinePanel.vue";
import FileTree from "../tree/FileTree.vue";
import { useSession } from "./inject";

const session = useSession();
</script>

<template>
    <ResizablePanelGroup direction="vertical" :auto-save-id="splitterSaveId(session.ctx.projectId, 'left')">
        <ResizablePanel id="tree" :order="1" :default-size="62" :min-size="20" class="flex min-h-0 flex-col">
            <FileTree />
        </ResizablePanel>
        <ResizableHandle gap />
        <ResizablePanel id="outline" :order="2" :default-size="38" :min-size="10" class="flex min-h-0 flex-col border-t border-border">
            <OutlinePanel />
        </ResizablePanel>
    </ResizablePanelGroup>
</template>
