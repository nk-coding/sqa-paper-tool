<script setup lang="ts">
/**
 * The picture: HyLiMo's own sprotty canvas, wired to the shared language server (adapted from
 * note's `DiagramCanvas.vue` and HyLiMo's website editor, both MIT). It holds no model of its own:
 * dragging an element asks the server what the text would have to say, the server answers with a
 * `workspace/applyEdit` that `document.ts` writes into the editor beside it, and the new text comes
 * back here as a new picture. That loop is hybrid live modelling.
 */
import "reflect-metadata";
import { DiagramActionNotification, DiagramCloseNotification, DiagramOpenNotification } from "@hylimo/diagram-protocol";
import { DiagramServerProxy, ResetCanvasBoundsAction, TYPES } from "@hylimo/diagram-ui";
import type { ActionHandlerRegistry, IActionDispatcher } from "sprotty";
import { RequestModelAction, type ActionMessage } from "sprotty-protocol";
import { onBeforeUnmount, onMounted, useTemplateRef } from "vue";
import { createCanvas, hasSize } from "./canvas";
import type { HylimoLanguageServer } from "./languageServer";

const props = defineProps<{
    server: HylimoLanguageServer;
    /** The document uri; also the canvas's client id (one canvas per open document). */
    uri: string;
    readOnly: boolean;
    /** Undo/redo over the picture are the text's, there is one document (Yjs undo of this editor). */
    undo: () => void;
    redo: () => void;
}>();

const wrapper = useTemplateRef<HTMLDivElement>("wrapper");
const canvas = createCanvas(props.readOnly);
const disposers: (() => void)[] = [];

function proxyClass(server: HylimoLanguageServer, uri: string) {
    return class SqaDiagramServerProxy extends DiagramServerProxy {
        override clientId = uri;

        override initialize(registry: ActionHandlerRegistry): void {
            super.initialize(registry);
            disposers.push(server.on<ActionMessage>(DiagramActionNotification.type.method, (message) => {
                if (message.clientId === this.clientId) this.messageReceived(message);
            }));
        }

        protected override sendMessage(message: ActionMessage): void {
            server.notify(DiagramActionNotification.type.method, message);
        }

        protected override handleUndo(): void {
            props.undo();
        }

        protected override handleRedo(): void {
            props.redo();
        }

        // A drag's edits arrive within Yjs' capture window, so they are one undo step already.
        protected override handleTransactionStart(): void {}

        protected override handleTransactionCommit(): void {}
    };
}

onMounted(() => {
    props.server.notify(DiagramOpenNotification.type.method, { clientId: props.uri, diagramUri: props.uri });
    const Proxy = proxyClass(props.server, props.uri);
    canvas.container.bind(Proxy).toSelf().inSingletonScope();
    canvas.container.bind(TYPES.ModelSource).toService(Proxy);
    const dispatcher = canvas.container.get<IActionDispatcher>(TYPES.IActionDispatcher);
    // The first picture is fitted to the canvas, so it waits until the canvas has a size: a pane
    // mounted hidden (the PDF-only layout) would fit it into 0 × 0, zoom 0.01 at NaN, and stay there.
    let requested = false;
    // Sprotty only listens to the window; a dragged splitter resizes the pane without one.
    // A pane hidden later keeps its last bounds; showing it again resizes it to the real ones.
    const observer = new ResizeObserver(() => {
        if (!hasSize(wrapper.value!)) return;
        if (requested) return void dispatcher.dispatch({ kind: ResetCanvasBoundsAction.KIND } satisfies ResetCanvasBoundsAction);
        requested = true;
        void dispatcher.request(RequestModelAction.create()).then((response) => dispatcher.dispatch(response));
    });
    observer.observe(wrapper.value!);
    disposers.push(() => observer.disconnect());
    // Keyboard shortcuts (undo, fit) are bound to the canvas SVG, which only takes focus by hand.
    const focus = (event: PointerEvent) => {
        if ((event.target as Element | null)?.closest(".toolbox-wrapper")) return;
        document.getElementById(canvas.widgetId)?.querySelector<SVGSVGElement>(":scope > svg")?.focus();
    };
    wrapper.value!.addEventListener("pointerdown", focus);
    disposers.push(() => wrapper.value?.removeEventListener("pointerdown", focus));
});

onBeforeUnmount(() => {
    props.server.notify(DiagramCloseNotification.type.method, props.uri);
    for (const dispose of disposers.splice(0)) dispose();
});
</script>

<template>
    <div ref="wrapper" class="hylimo-canvas relative h-full min-h-0 overflow-hidden" data-testid="hylimo-canvas">
        <div :id="canvas.widgetId" class="h-full" />
    </div>
</template>
