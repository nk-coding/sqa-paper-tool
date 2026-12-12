/**
 * Colours and names of the other people's cursors and selections in one editor. y-monaco draws
 * them as decorations with per-client classes (`yRemoteSelection-<id>`,
 * `yRemoteSelectionHead-<id>`); this writes one <style> per binding with each client's colour
 * from its awareness state, and the name as a label that appears on hovering the caret.
 */
import type { Awareness } from "y-protocols/awareness";
import type { IDisposable } from "monaco-editor";

const HEX = /^#[0-9a-f]{6}$/i;

/** A CSS string literal of untrusted text (names come from other clients). */
function cssString(text: string): string {
    return `"${text.replace(/[\\"]/g, "\\$&").replace(/[\n\r\f]/g, " ").slice(0, 60)}"`;
}

function rulesFor(clientId: number, name: string, color: string): string {
    const c = HEX.test(color) ? color : "#64748b";
    return [
        `.yRemoteSelection-${clientId}{background-color:${c}33}`,
        `.yRemoteSelectionHead-${clientId}{--remote-color:${c}}`,
        `.yRemoteSelectionHead-${clientId}::after{content:${cssString(name)}}`,
    ].join("\n");
}

/** Keeps the cursor colours/names of `awareness` in a style element until disposed. */
export function remoteCursorStyles(awareness: Awareness): IDisposable {
    const style = document.createElement("style");
    style.dataset.remoteCursors = "";
    document.head.appendChild(style);
    const render = () => {
        const rules: string[] = [];
        for (const [client, state] of awareness.getStates()) {
            if (client === awareness.clientID) continue;
            const user = state.user as { name?: string; color?: string } | undefined;
            rules.push(rulesFor(client, user?.name ?? "?", user?.color ?? ""));
        }
        style.textContent = rules.join("\n");
    };
    render();
    awareness.on("change", render);
    return {
        dispose() {
            awareness.off("change", render);
            style.remove();
        },
    };
}
