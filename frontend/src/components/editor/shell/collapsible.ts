/**
 * A resizable panel that is collapsed to 0 instead of unmounted when it is hidden, so its content
 * (file tree, outline, search results, the chat dock's composer and scroll) survives being toggled.
 * reka's `expand()` restores the size the panel had before. Dragging the panel shut or open again
 * reports back through `onDragged`.
 */
import { onMounted, ref, watch, type Ref } from "vue";

/** What reka's SplitterPanel exposes (forwarded by the ResizablePanel wrapper, untyped there). */
export interface PanelApi {
    collapse(): void;
    expand(): void;
    isCollapsed: boolean;
}

export function useCollapsiblePanel(shown: () => boolean, onDragged: (open: boolean) => void) {
    const panel = ref<PanelApi | null>(null);
    /** Set while we collapse/expand: the events that causes are ours, not a drag. */
    let applying = true;

    function apply(open: boolean) {
        const p = panel.value;
        if (!p) return;
        applying = true;
        if (open && p.isCollapsed) p.expand();
        else if (!open && !p.isCollapsed) p.collapse();
        requestAnimationFrame(() => (applying = false));
    }

    function changed() {
        const p = panel.value;
        if (applying || !p) return;
        if (p.isCollapsed === shown()) onDragged(!p.isCollapsed);
    }

    // The panel group lays its panels out after mounting: apply from the next frame on.
    onMounted(() => requestAnimationFrame(() => {
        apply(shown());
        watch(shown, apply);
    }));
    /** Function ref for the panel: `:ref="bind"`. */
    const bind = (el: unknown) => (panel.value = (el as PanelApi | null) ?? null);
    return { panel: panel as Ref<PanelApi | null>, bind, changed };
}
