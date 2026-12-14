<script setup lang="ts">
/**
 * A HyLiMo diagram (`.hyl`) in a tab: the hybrid editor (docs/develop/hylimo.md). Left the source
 * in the ordinary project editor (Monaco on the live Y.Text: collaborators, comments, undo as in
 * every text file), right the diagram, drawn live from that text and editable by dragging, which
 * writes back into the text. A resizable split, remembered per project.
 *
 * Loaded on demand (`EditorArea.vue`, `defineAsyncComponent`): HyLiMo, sprotty and the language
 * server worker are their own chunks and stay out of the shell until a diagram opens.
 */
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { splitterSaveId } from "@/lib/writing/prefs";
import type { Diagnostic, EditorFile } from "@/lib/writing/types";
import CodeEditor from "../CodeEditor.vue";
import { useSession } from "../shell/inject";
import DiagramPane from "./DiagramPane.vue";
import "./hylimo.css";

defineProps<{ file: EditorFile; readOnly: boolean; diagnostics: Diagnostic[]; active: boolean }>();
const session = useSession();
</script>

<template>
    <ResizablePanelGroup
        direction="horizontal"
        :auto-save-id="splitterSaveId(session.ctx.projectId, 'hylimo')"
        class="min-h-0 flex-1"
        data-testid="hylimo-editor"
    >
        <ResizablePanel id="hylimo-source" :order="1" :default-size="45" :min-size="20" class="flex min-h-0 flex-col">
            <CodeEditor :file="file" :read-only="readOnly" :diagnostics="diagnostics" :active="active" />
        </ResizablePanel>
        <ResizableHandle />
        <ResizablePanel id="hylimo-diagram" :order="2" :default-size="55" :min-size="20" class="flex min-h-0 flex-col">
            <DiagramPane :file="file" :read-only="readOnly" />
        </ResizablePanel>
    </ResizablePanelGroup>
</template>
