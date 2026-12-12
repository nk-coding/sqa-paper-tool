/**
 * The project workbench's right side panel (VS Code's secondary side bar), first used for the
 * agent chat (`ChatDock`). Open state is remembered across projects; its width is a splitter of
 * the workbench (remembered per project). Toggle: the button at the right end of the top bar
 * (`RightPanelToggle`) or Ctrl/Cmd+Alt+B.
 */
import { ref, watch } from "vue";

export type RightPanelTab = "chat";

const KEY = "sqa-papers-right-panel";

function stored(): boolean {
    try {
        return typeof localStorage !== "undefined" && localStorage.getItem(KEY) === "1";
    } catch {
        return false;
    }
}

const open = ref(stored());
const tab = ref<RightPanelTab>("chat");
watch(open, (v) => {
    try {
        localStorage.setItem(KEY, v ? "1" : "0");
    } catch {
        // private mode: not remembered
    }
});

export function useRightPanel() {
    return {
        open,
        tab,
        toggle(): void {
            open.value = !open.value;
        },
        show(which: RightPanelTab = "chat"): void {
            tab.value = which;
            open.value = true;
        },
    };
}
