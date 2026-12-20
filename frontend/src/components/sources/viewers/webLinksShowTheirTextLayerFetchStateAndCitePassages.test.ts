import { afterEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, nextTick } from "vue";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { TooltipProvider } from "@/components/ui/tooltip";
import type { SourcesApi } from "@/lib/sources/api";
import type { SourceBrief, SourceFetch } from "@/lib/sources/types";
import {
    blockDiff, blockPieces, fetchErrorKey, fetchPending, parsePassage, passageBlocks, passageMarks, passageSelector,
    selectionSelector, type WebLayer,
} from "@/lib/sources/web";
import WebFetchBar from "./WebFetchBar.vue";
import WebSourceDiff from "./WebSourceDiff.vue";
import WebSourceViewer from "./WebSourceViewer.vue";

// Monaco does not run in jsdom: a stand-in that shows what the viewer hands it and emits a line selection.
vi.mock("../MonacoText.vue", async () => {
    const { defineComponent, h } = await import("vue");
    return {
        default: defineComponent({
            name: "MonacoText",
            props: ["text", "format", "readOnly", "highlight", "label"],
            emits: ["lines"],
            setup(props, { emit }) {
                return () => h("pre", { "data-monaco": props.format, "data-highlight": JSON.stringify(props.highlight), onClick: () => emit("lines", { start: 2, end: 3 }) }, props.text);
            },
        }),
    };
});

/**
 * A web link shows its extracted text layer in our typography, never the fetched HTML (ADR 2 §9); the
 * header says where it came from, when, and how the worker's fetch went; selecting cites sentences,
 * a click a paragraph, a heading's button its section (the selectors `sources/resolve/web.py` reads).
 * A code link shows its lines like a code source and is cited by lines (`L<a>-L<b>`).
 */

/** The layer as `layer_view` answers it: blocks joined by a blank line, offsets page-wide. */
function layerOf(blocks: { text: string; level?: number; cuts?: [number, number][] }[], sections: [number, number][]): WebLayer {
    let at = 0;
    let s = 0;
    const out = blocks.map((b, i) => {
        const cuts = b.cuts ?? [[0, b.text.length]];
        const block = {
            no: i + 1, key: `p:${i + 1}`, level: b.level ?? 0, start: at, end: at + b.text.length, text: b.text,
            sentences: cuts.map(([x, y]) => ({ no: ++s, start: at + x, end: at + y })),
        };
        at += b.text.length + 2;
        return block;
    });
    return { title: "Docs", format: "html", blocks: out, sections: sections.map(([first, last], i) => ({ no: i + 1, first, last })) };
}

const LAYER = layerOf([
    { text: "Setup", level: 1 },
    { text: "First one. Second <b>two</b>.", cuts: [[0, 10], [11, 29]] },
    { text: "Results", level: 2 },
    { text: "Precision is 0.87." },
], [[1, 4], [3, 4]]);

function fetchState(state: SourceFetch["state"], code: SourceFetch["code"] = null): SourceFetch {
    return { state, job_id: 1, requested_at: null, requested_via: "user", started_at: null, finished_at: null, error: code ? "detail" : null, code, new_version: null, version: null, seq: null };
}

function brief(over: Partial<SourceBrief> = {}): SourceBrief {
    return {
        id: "w1", key: "vendor-docs", kind: "web", format: "html", name: "Vendor docs", origin: "url", path: null,
        url: "https://docs.example.org/guide", confidential: false, confidential_locked: false,
        head: { id: "v1", version: "aaaaaaaaaaaa", seq: 1, size: 1, created_at: "" }, address: "src:vendor-docs",
        citations: { current: 0, lost: 0, claims: 0 }, fetch: fetchState("done"), created_via: "user", created_at: "", updated_at: "",
        ...over,
    };
}

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    vi.useRealTimers();
});

function mountIn(component: object, props: Record<string, unknown>) {
    wrapper = mount(defineComponent({ render: () => h(TooltipProvider, () => h(component, props)) }), {
        global: { plugins: [createI18n({ legacy: false, locale: "en", missingWarn: false, fallbackWarn: false })] },
        attachTo: document.body,
    });
    return wrapper;
}

describe("web passages", () => {
    it("parse and spell selectors as the server does", () => {
        expect(parsePassage("s:4-6")).toEqual({ unit: "s", start: 4, end: 6 });
        expect(parsePassage("p:3")).toEqual({ unit: "p", start: 3, end: 3 });
        expect(parsePassage("sec:2")).toEqual({ unit: "sec", start: 2, end: 2 });
        expect(parsePassage("L3")).toBeNull();
        expect(passageSelector("s", 6, 4)).toBe("s:4-6");
        expect(passageSelector("p", 2)).toBe("p:2");
        expect(passageSelector("sec", 3, 3)).toBe("sec:3");
    });

    it("cut a block into its sentences and mark what a selector cites", () => {
        expect(blockPieces(LAYER.blocks[1]).map((p) => [p.no, p.text])).toEqual([[2, "First one."], [null, " "], [3, "Second <b>two</b>."]]);
        expect(passageMarks(LAYER, "s:3")).toMatchObject({ sentences: new Set([3]), first: 2 });
        expect(passageMarks(LAYER, "p:2-3")).toMatchObject({ blocks: new Set([2, 3]), first: 2 });
        expect(passageMarks(LAYER, "sec:2")).toMatchObject({ blocks: new Set([3, 4]), first: 3 });
        expect(passageMarks(LAYER, "sec:9").first).toBeNull();
        expect(passageBlocks(LAYER, "s:2-3")).toEqual(new Set([2]));
    });

    it("map a selection to sentences, else to paragraphs", () => {
        expect(selectionSelector({ block: 4, sentence: 5 }, { block: 2, sentence: 2 })).toBe("s:2-5");
        expect(selectionSelector({ block: 2, sentence: null }, { block: 4, sentence: 5 })).toBe("p:2-4");
        expect(selectionSelector({ block: null, sentence: null }, { block: 4, sentence: 5 })).toBeNull();
    });

    it("diff two versions block by block", () => {
        const a = [{ no: 1, level: 1, text: "Setup" }, { no: 2, level: 0, text: "Old." }, { no: 3, level: 0, text: "Kept." }];
        const b = [{ no: 1, level: 1, text: "Setup" }, { no: 2, level: 0, text: "New." }, { no: 3, level: 0, text: "Kept." }, { no: 4, level: 0, text: "More." }];
        expect(blockDiff(a, b).map((r) => [r.op, r.text, r.from, r.to])).toEqual([
            ["same", "Setup", 1, 1], ["removed", "Old.", 2, null], ["added", "New.", null, 2], ["same", "Kept.", 3, 3], ["added", "More.", null, 4],
        ]);
    });

    it("know the fetch states that are still running and name a failure by its code", () => {
        expect(fetchPending(fetchState("queued"))).toBe(true);
        expect(fetchPending(fetchState("fetching"))).toBe(true);
        expect(fetchPending(fetchState("failed", "refused"))).toBe(false);
        expect(fetchPending(null)).toBe(false);
        expect(fetchErrorKey(fetchState("failed", "pdf"))).toBe("sources.web.error.pdf");
        expect(fetchErrorKey({ ...fetchState("failed"), code: "weird" as never })).toBe("sources.web.error.failed");
    });
});

describe("the web link header", () => {
    it("links the URL without referrer and polls a queued fetch until it is done", async () => {
        vi.useFakeTimers();
        const done = brief({ head: { id: "v2", version: "bbbbbbbbbbbb", seq: 2, size: 1, created_at: "" } });
        const get = vi.fn().mockResolvedValueOnce(brief({ fetch: fetchState("fetching") })).mockResolvedValueOnce(done);
        const api = { get } as unknown as SourcesApi;
        mountIn(WebFetchBar, { api, source: brief({ fetch: fetchState("queued") }), meta: { fetched_at: "2026-12-14T10:00:00Z" }, canRefetch: false });
        const bar = wrapper!.findComponent(WebFetchBar);
        const link = wrapper!.find("a[data-web-url]");
        expect(link.attributes("href")).toBe("https://docs.example.org/guide");
        expect(link.attributes("target")).toBe("_blank");
        expect(link.attributes("rel")).toBe("noreferrer noopener");
        expect(wrapper!.find("[data-web-fetch-state='queued']").exists()).toBe(true);
        expect(wrapper!.find("[data-web-refetch]").exists()).toBe(false);
        await vi.advanceTimersByTimeAsync(2000);
        expect(wrapper!.find("[data-web-fetch-state='fetching']").exists()).toBe(true);
        await vi.advanceTimersByTimeAsync(2000);
        expect(get).toHaveBeenCalledTimes(2);
        expect(bar.emitted("updated")?.at(-1)).toEqual([done]);
        await vi.advanceTimersByTimeAsync(6000);
        expect(get).toHaveBeenCalledTimes(2); // done: no more polling
    });

    it("names a failed fetch by its code and lets editors refetch", async () => {
        const queued = brief({ fetch: fetchState("queued") });
        const api = { get: vi.fn(async () => queued), refetch: vi.fn(async () => queued) } as unknown as SourcesApi;
        mountIn(WebFetchBar, { api, source: brief({ fetch: fetchState("failed", "timeout") }), meta: null, canRefetch: true });
        expect(wrapper!.find("[data-web-fetch-error]").attributes("data-web-fetch-error")).toBe("timeout");
        expect(wrapper!.find("[data-web-fetch-error]").text()).toBe("sources.web.error.timeout");
        await wrapper!.find("[data-web-refetch]").trigger("click");
        await flushPromises();
        expect(api.refetch).toHaveBeenCalledWith("vendor-docs");
        expect(wrapper!.findComponent(WebFetchBar).emitted("updated")).toEqual([[queued]]);
        expect(wrapper!.find("[data-web-fetch-state='queued']").exists()).toBe(true);
    });
});

describe("the web link viewer", () => {
    async function showWeb(mode: "view" | "focus", selector = "") {
        const api = {
            content: vi.fn(async () => ({ layer: LAYER, meta: { fetched_at: "2026-12-14T10:00:00Z" }, text: "" })),
            get: vi.fn(),
        } as unknown as SourcesApi;
        const props = { api, source: brief({ id: `w-${mode}-${selector}` }), version: "aaaaaaaaaaaa", head: true, selector, mode, editable: false };
        mountIn(WebSourceViewer, props);
        await flushPromises();
        await nextTick();
        return wrapper!.findComponent(WebSourceViewer);
    }

    it("renders headings by level and paragraphs as text, never as HTML", async () => {
        await showWeb("view");
        const text = wrapper!.find("[data-web-text]");
        expect(text.findAll("h1").map((e) => e.text())).toEqual(["Setup"]);
        expect(text.find("h2").text()).toContain("Results");
        expect(text.findAll("p").length).toBe(2);
        expect(text.find("b").exists()).toBe(false);
        expect(text.text()).toContain("Second <b>two</b>.");
    });

    it("cites a clicked paragraph, a section from its heading and the sentences a selection touches", async () => {
        const viewer = await showWeb("view");
        await wrapper!.find("[data-block='4']").trigger("mouseup");
        await wrapper!.find("[data-web-cite-section='2']").trigger("click");
        const range = document.createRange();
        range.setStart(wrapper!.find("[data-s='2']").element.firstChild!, 2);
        range.setEnd(wrapper!.find("[data-s='3']").element.firstChild!, 4);
        window.getSelection()!.removeAllRanges();
        window.getSelection()!.addRange(range);
        await wrapper!.find("[data-s='3']").trigger("mouseup");
        expect(viewer.emitted("select")).toEqual([["p:4"], ["sec:2"], ["s:2-3"]]);
    });

    async function showLink(layer: WebLayer, selector: string) {
        const api = { content: vi.fn(async () => ({ layer, meta: {}, text: "" })), get: vi.fn() } as unknown as SourcesApi;
        mountIn(WebSourceViewer, { api, source: brief({ id: `w-${layer.format}-${selector}` }), version: "aaaaaaaaaaaa", head: true, selector, mode: "view", editable: false });
        await flushPromises();
        await nextTick();
        return wrapper!.findComponent(WebSourceViewer);
    }

    it("shows a code link as lines, marks the cited ones and cites a selection by lines", async () => {
        const code = { ...LAYER, format: "code", language: "python", line_text: "import json\n\ndef f1(p, r):" };
        const viewer = await showLink(code, "L3");
        const lines = wrapper!.find("[data-monaco]");
        expect(lines.attributes("data-monaco")).toBe("python");
        expect(lines.text()).toBe("import json\n\ndef f1(p, r):");
        expect(JSON.parse(lines.attributes("data-highlight")!)).toEqual({ start: 3, end: 3 });
        expect(wrapper!.find("[data-web-text]").exists()).toBe(false);
        await lines.trigger("click");
        expect(viewer.emitted("select")).toEqual([["L2-L3"]]);
    });

    it("shows a plain-text link by lines only when its cited span is lines", async () => {
        const text = { ...LAYER, format: "text", line_text: "First one.\nSecond." };
        await showLink(text, "L2");
        expect(wrapper!.find("[data-monaco]").exists()).toBe(true);
        wrapper!.unmount();
        await showLink(text, "s:2");
        expect(wrapper!.find("[data-monaco]").exists()).toBe(false);
        expect(wrapper!.find("[data-web-text]").exists()).toBe(true);
    });

    it("marks the cited passage in focus mode and selects nothing there", async () => {
        const viewer = await showWeb("focus", "s:3");
        expect(wrapper!.findAll("[data-cited]").map((e) => e.attributes("data-s"))).toEqual(["3"]);
        expect(wrapper!.find("[data-web-cite-section]").exists()).toBe(false);
        await wrapper!.find("[data-block='4']").trigger("mouseup");
        expect(viewer.emitted("select")).toBeUndefined();
    });
});

describe("the web link diff", () => {
    it("compares two fetches block by block and marks the cited passage on both sides", async () => {
        const after = layerOf([
            { text: "Setup", level: 1 },
            { text: "First one. Second <b>two</b>.", cuts: [[0, 10], [11, 29]] },
            { text: "Results", level: 2 },
            { text: "Precision is 0.91." },
        ], [[1, 4], [3, 4]]);
        const content = vi.fn(async (_key: string, version: string) => ({ layer: version === "old" ? LAYER : after, meta: {}, text: "" }));
        const api = { content } as unknown as SourcesApi;
        mountIn(WebSourceDiff, { api, source: brief({ id: "w-diff" }), from: "old", to: "new", fromSelector: "p:4", toSelector: "p:4" });
        await flushPromises();
        await nextTick();
        const rows = wrapper!.findAll("[data-op]");
        expect(rows.map((r) => r.attributes("data-op"))).toEqual(["same", "same", "same", "removed", "added"]);
        expect(rows[3].text()).toContain("Precision is 0.87.");
        expect(rows[3].attributes("data-cited")).toBe("before");
        expect(rows[4].attributes("data-cited")).toBe("now");
        expect(wrapper!.find("[data-web-text]").exists()).toBe(false);
    });
});
