/**
 * Opening the project search (the Search & replace section of the project rail) from anywhere:
 * Ctrl/Cmd+Shift+F seeds it with the editor's selection. The project shell provides this state
 * and shows the search panel; ProjectSearch.vue follows the focus requests.
 */
import { ref, type InjectionKey, type Ref } from "vue";

export interface LeftPaneState {
    /** Set by Ctrl/Cmd+Shift+F: focus the search field (seeded with the editor's selection). */
    focusRequest: Ref<{ seed: string; nonce: number } | null>;
    openSearch(seed?: string): void;
}

export const LEFT_PANE: InjectionKey<LeftPaneState> = Symbol("left-pane");

/** A selection worth searching for: one line, not too long. */
export function searchSeed(selected: string): string {
    return selected && !selected.includes("\n") && selected.length <= 200 ? selected : "";
}

/** `show` brings the search panel on screen (the shell navigates to the search section). */
export function createLeftPane(show: () => void): LeftPaneState {
    const focusRequest = ref<{ seed: string; nonce: number } | null>(null);
    let nonce = 0;
    return {
        focusRequest,
        openSearch(seed = "") {
            show();
            focusRequest.value = { seed, nonce: ++nonce };
        },
    };
}
