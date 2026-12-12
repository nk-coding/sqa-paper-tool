import { describe, expect, it } from "vitest";
import type { Awareness } from "y-protocols/awareness";
import { remoteCursorStyles } from "./remoteCursors";

function fakeAwareness(states: Map<number, Record<string, unknown>>) {
    const listeners = new Set<() => void>();
    return {
        clientID: 1,
        getStates: () => states,
        on: (_: string, fn: () => void) => listeners.add(fn),
        off: (_: string, fn: () => void) => listeners.delete(fn),
        emit: () => listeners.forEach((fn) => fn()),
    };
}

describe("remote cursor styles", () => {
    it("colours other clients, escapes their names and drops bad colours", () => {
        const states = new Map<number, Record<string, unknown>>([
            [1, { user: { name: "me", color: "#111111" } }],
            [7, { user: { name: 'Eve"}body{display:none}\\', color: "red;}body{x:y" } }],
            [9, { user: { name: "Ada", color: "#2563eb" } }],
        ]);
        const aw = fakeAwareness(states);
        const sub = remoteCursorStyles(aw as unknown as Awareness);
        const css = document.head.querySelector("style[data-remote-cursors]")!.textContent!;
        expect(css).not.toContain("yRemoteSelection-1{");
        expect(css).toContain(".yRemoteSelection-9{background-color:#2563eb33}");
        expect(css).toContain('content:"Ada"');
        expect(css).toContain('content:"Eve\\"}body{display:none}\\\\"');
        expect(css).toContain("--remote-color:#64748b");
        expect(css).not.toContain("red;");

        states.delete(9);
        aw.emit();
        expect(document.head.querySelector("style[data-remote-cursors]")!.textContent).not.toContain("Ada");
        sub.dispose();
        expect(document.head.querySelector("style[data-remote-cursors]")).toBeNull();
    });
});
