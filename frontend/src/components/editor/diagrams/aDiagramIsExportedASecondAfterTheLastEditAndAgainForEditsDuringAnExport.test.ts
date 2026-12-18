// Guard (docs/develop/diagrams.md "When it is written"): this browser's own diagram edits are exported
// 1 s after the last one (the server builds the moment the PDF arrives), and an edit made while an
// export runs, which found the export busy, is exported right after it instead of never.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, ref } from "vue";
import { mount } from "@vue/test-utils";
import * as Y from "yjs";
import type { EditorFile } from "@/lib/writing/types";

const writes: { done: () => void }[] = [];
vi.mock("../shell/inject", () => ({ useSession: () => ({ api: {} }) }));
vi.mock("./export", () => ({
    writeDiagramPdf: (_api: unknown, _target: unknown, render: () => Promise<unknown>) =>
        new Promise((resolve) => {
            void render();
            writes.push({ done: () => resolve({ status: "written" }) });
        }),
}));

const { useDiagramExport } = await import("./useDiagramExport");

function setup() {
    const doc = new Y.Doc();
    const ytext = doc.getText("content");
    const rendered: string[] = [];
    const diagram = ref({ ytext, applyEdit: () => {}, renderPdf: async () => (rendered.push(ytext.toString()), { pdf: new Uint8Array(), errors: [] }) });
    const file = ref({ id: "f", path: "figures/flow.hyl" } as EditorFile);
    mount(defineComponent({ setup: () => (useDiagramExport(file, diagram, ref(false)), () => h("div")) }));
    // A local edit: a transaction without a remote origin.
    const type = (s: string) => doc.transact(() => ytext.insert(ytext.length, s));
    return { type, rendered };
}

describe("useDiagramExport", () => {
    beforeEach(() => {
        vi.useFakeTimers();
        writes.length = 0;
    });
    afterEach(() => vi.useRealTimers());

    it("exports one second after this browser's last edit", async () => {
        const { type, rendered } = setup();
        type("a");
        await vi.advanceTimersByTimeAsync(900);
        type("b");
        await vi.advanceTimersByTimeAsync(900);
        expect(rendered).toEqual([]);
        await vi.advanceTimersByTimeAsync(150);
        expect(rendered).toEqual(["ab"]);
    });

    it("exports an edit made while an export ran right after it", async () => {
        const { type, rendered } = setup();
        type("a");
        await vi.advanceTimersByTimeAsync(1000);
        expect(rendered).toEqual(["a"]);
        type("b");
        await vi.advanceTimersByTimeAsync(1000); // the timer fires while the first export still runs
        expect(rendered).toEqual(["a"]);
        writes[0]!.done();
        await vi.advanceTimersByTimeAsync(0);
        expect(rendered).toEqual(["a", "ab"]);
    });
});
