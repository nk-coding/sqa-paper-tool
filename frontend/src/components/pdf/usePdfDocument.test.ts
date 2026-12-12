import { afterEach, describe, expect, it, vi } from "vitest";
import { effectScope, nextTick, ref } from "vue";

interface FakeTask {
    url: string;
    promise: Promise<unknown>;
    destroyed: boolean;
    destroy: () => Promise<void>;
    resolve: () => void;
    onProgress?: unknown;
}

const tasks: FakeTask[] = [];

vi.mock("./pdfjs", () => ({ loadPdfjs: async () => ({ getDocument: fakeGetDocument }) }));

function fakeGetDocument({ url }: { url: string }) {
    let resolve!: (v: unknown) => void;
    let reject!: (e: unknown) => void;
    const promise = new Promise((res, rej) => ((resolve = res), (reject = rej)));
    promise.catch(() => undefined);
    const page = { getViewport: () => ({ width: 600, height: 800 }), getTextContent: async () => ({ items: [] }) };
    const task: FakeTask = {
        url,
        promise,
        destroyed: false,
        destroy: async () => {
            task.destroyed = true;
            reject(new Error("Loading aborted"));
        },
        resolve: () => resolve({ numPages: 3, getPage: async () => page }),
    };
    tasks.push(task);
    return task;
}

import { usePdfDocument } from "./usePdfDocument";

const flush = async () => {
    for (let i = 0; i < 5; i++) await nextTick();
};

afterEach(() => {
    tasks.length = 0;
});

describe("usePdfDocument lifecycle", () => {
    it("destroys the document when its scope (the viewer) goes away", async () => {
        const scope = effectScope();
        const pdf = scope.run(() => usePdfDocument({ url: () => "/a.pdf" }))!;
        await flush();
        tasks[0]!.resolve();
        await flush();
        expect(pdf.numPages.value).toBe(3);
        scope.stop();
        await flush();
        expect(tasks[0]!.destroyed).toBe(true);
    });

    it("a quick switch A → B leaves no loading task behind", async () => {
        const url = ref<string | null>("/a.pdf");
        const scope = effectScope();
        const pdf = scope.run(() => usePdfDocument({ url }))!;
        url.value = "/b.pdf";
        await flush();
        url.value = "/c.pdf";
        await flush();
        for (const t of tasks) t.resolve();
        await flush();
        const live = tasks.filter((t) => !t.destroyed);
        expect(live.map((t) => t.url)).toEqual(["/c.pdf"]);
        expect(pdf.numPages.value).toBe(3);
        scope.stop();
        await flush();
        expect(tasks.every((t) => t.destroyed)).toBe(true);
    });
});
