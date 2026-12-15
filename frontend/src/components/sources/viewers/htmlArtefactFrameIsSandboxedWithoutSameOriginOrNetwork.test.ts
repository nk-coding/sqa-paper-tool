import { afterEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, nextTick } from "vue";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ARTEFACT_CSP_META, ARTEFACT_FRAME_CSP, ARTEFACT_SRCDOC_PREFIX, artefactFrameIsSafe, type ArtefactDocument } from "@/lib/sources/artefact";
import type { SourcesApi } from "@/lib/sources/api";
import type { SourceBrief } from "@/lib/sources/types";
import adr from "../../../../../docs/develop/decisions/0002-validation-sources-and-groups.md?raw";
import backendArtefacts from "../../../../../backend/src/sqa_papers/sources/artefacts.py?raw";
import HtmlArtefactViewer from "./HtmlArtefactViewer.vue";
import viewerSource from "./HtmlArtefactViewer.vue?raw";

/**
 * An HTML artefact is a page an agent wrote: its scripts must run (charts), but never as the app.
 * docs/develop/claim-verification.md "The sandboxed viewer" lists the rules this guard checks: one way
 * in (`srcdoc` in a frame whose `sandbox` is the static `allow-scripts` and nothing else), the
 * no-network policy checked before rendering, no channel back from the frame, the Elements list as the
 * only way to choose an element, and the blocked-references notice.
 */
const viewerFiles = import.meta.glob<string>(["/src/components/sources/**/*.{vue,ts}", "/src/lib/sources/**/*.ts", "!**/*.test.ts"], {
    query: "?raw", import: "default", eager: true,
});
const appFiles = import.meta.glob<string>(["/src/**/*.{vue,ts}", "!**/*.test.ts"], { query: "?raw", import: "default", eager: true });

const template = viewerSource.slice(viewerSource.indexOf("<template>"));
const frames = template.match(/<iframe\b[^>]*>/g) ?? [];

/** The policy the ADR writes down in §9 "No network". */
const adrPolicy = /<meta http-equiv="Content-Security-Policy" content="(default-src [^"]+)">/.exec(adr)?.[1];
/** `FRAME_CSP` of sources/artefacts.py: its adjacent string literals joined. */
const backendPolicy = /FRAME_CSP = \(([\s\S]*?)\)\n/.exec(backendArtefacts)?.[1].match(/"([^"]*)"/g)?.map((s) => s.slice(1, -1)).join("");

const source: SourceBrief = {
    id: "s1", key: "rq1-explorer", kind: "html", format: "html", name: "RQ1 explorer", origin: "artefact", path: null, url: null,
    confidential: false, confidential_locked: false, head: { id: "v1", version: "3f2a9c1b04de", seq: 1, size: 10, created_at: "" },
    address: "src:rq1-explorer@3f2a9c1b04de", citations: { current: 0, lost: 0, claims: 0 }, fetch: null,
    created_via: "token", created_at: "", updated_at: "",
};

function documentOf(over: Partial<ArtefactDocument> = {}): ArtefactDocument {
    return {
        source, version: "3f2a9c1b04de", seq: 1, head: true, address: source.address, title: "RQ1",
        srcdoc: `${ARTEFACT_SRCDOC_PREFIX}<!DOCTYPE html><html><body><p id="intro">Precision is 0.87.</p><div id="chart"></div><script>1</script></body></html>`,
        frame_csp: ARTEFACT_FRAME_CSP,
        elements: [
            { key: "intro", selector: "el:intro", tag: "p", generated: false, chars: 18, text: "Precision is 0.87.", truncated: false },
            { key: "chart", selector: "el:chart", tag: "div", generated: false, chars: 0, text: "", truncated: false },
            { key: "h2.1", selector: "el:h2.1", tag: "h2", generated: true, chars: 7, text: "Results", truncated: false },
        ],
        elements_truncated: false, text_chars: 30, scripts: 1,
        external_refs: [{ element: "img", attribute: "src", url: "https://tracker.example/p.gif" }],
        external_ref_count: 1, blocked: "External references are blocked at view time.",
        ...over,
    };
}

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    vi.restoreAllMocks();
});

async function show(doc: ArtefactDocument, mode: "view" | "pick" | "focus" = "view", selector = "") {
    const api = { document: vi.fn(async () => doc) } as unknown as SourcesApi;
    const props = { api, source, version: doc.version, head: true, selector, mode, editable: false };
    wrapper = mount(defineComponent({ render: () => h(TooltipProvider, () => h(HtmlArtefactViewer, props)) }), {
        global: { plugins: [createI18n({ legacy: false, locale: "en", missingWarn: false, fallbackWarn: false })] },
        attachTo: document.body,
    });
    await flushPromises();
    await nextTick();
    return { api, viewer: wrapper.findComponent(HtmlArtefactViewer) };
}

describe("the HTML artefact frame", () => {
    it("is one iframe from srcdoc whose sandbox is the static allow-scripts and nothing else", () => {
        expect(frames).toHaveLength(1);
        const frame = frames[0];
        expect(frame).toMatch(/\ssandbox="allow-scripts"/);
        expect(frame).not.toMatch(/(?::|v-bind:)sandbox=/);
        expect(frame).not.toMatch(/\sv-bind[=\s>]/);
        expect(frame).toMatch(/\sreferrerpolicy="no-referrer"/);
        expect(frame).toMatch(/\sallow=""/);
        expect(frame).toMatch(/\s:srcdoc="doc\.srcdoc"/);
        expect(frame).not.toMatch(/\s(?::|v-bind:)?src=/);
    });

    it("never grants same origin, top navigation, popups, forms, modals or downloads anywhere in the app", () => {
        const loosening = /allow-(same-origin|top-navigation|popups|forms|modals|downloads|pointer-lock|presentation|storage-access)/;
        const offenders = Object.entries(appFiles).filter(([, src]) => loosening.test(src)).map(([file]) => file);
        expect(offenders).toEqual([]);
    });

    it("has no other way in: no v-html, innerHTML, document.write, blob: or data: page, raw route", () => {
        expect(Object.keys(viewerFiles).length).toBeGreaterThan(10);
        expect(Object.keys(appFiles).length).toBeGreaterThan(100);
        for (const [file, src] of Object.entries(viewerFiles)) {
            const code = src.replace(/\/\*\*[\s\S]*?\*\/|^\s*\/\/.*$/gm, "");
            expect(code, file).not.toMatch(/v-html|innerHTML|outerHTML|document\.write|createObjectURL|data:text\/html/);
        }
        expect(viewerSource).not.toMatch(/rawUrl|\.raw\(/);
    });

    it("listens to nothing the frame sends", () => {
        for (const [file, src] of Object.entries(viewerFiles)) {
            expect(src, file).not.toMatch(/["']message["']|onmessage|postMessage|contentWindow|contentDocument/);
        }
    });
});

describe("the no-network policy", () => {
    it("is the ADR's literal, and the server inserts the same one", () => {
        expect(adrPolicy).toBeTruthy();
        expect(ARTEFACT_FRAME_CSP).toBe(adrPolicy);
        expect(backendPolicy).toBe(adrPolicy);
    });

    it("is put first by the server: its doctype, then the meta, then the page unchanged", () => {
        expect(ARTEFACT_SRCDOC_PREFIX).toBe(`<!DOCTYPE html>${ARTEFACT_CSP_META}`);
        expect(backendArtefacts).toContain('SRCDOC_PREFIX = "<!DOCTYPE html>" + CSP_META');
        expect(backendArtefacts).toMatch(/return SRCDOC_PREFIX \+ text\n/);
    });

    it("is checked before the frame renders: the exact policy, the srcdoc starting with exactly the prefix", () => {
        const page = "<!doctype html><html><body>x</body></html>";
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: ARTEFACT_SRCDOC_PREFIX + page })).toBe(true);
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: ARTEFACT_SRCDOC_PREFIX })).toBe(true);
        // A looser policy, a missing meta, a meta after content, a different meta: no frame.
        const loose = ARTEFACT_FRAME_CSP.replace("connect-src 'none'", "connect-src *");
        expect(artefactFrameIsSafe({ frame_csp: loose, srcdoc: `<!DOCTYPE html>${ARTEFACT_CSP_META.replace(ARTEFACT_FRAME_CSP, loose)}${page}` })).toBe(false);
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: `<!DOCTYPE html>${page}` })).toBe(false);
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: `<!DOCTYPE html><script>fetch("x")</script>${ARTEFACT_CSP_META}` })).toBe(false);
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: `<!DOCTYPE html>${ARTEFACT_CSP_META.replace("'none'", "*")}${page}` })).toBe(false);
        expect(artefactFrameIsSafe(null)).toBe(false);
    });

    it("refuses anything in front of the prefix, the comment that ends at <!--> included", () => {
        const page = "<p>x</p>";
        // HTML ends this "comment" at `<!-->`: the script would run before a meta placed after the comments.
        const trick = `<!--><script>fetch("//x")</script>--><!doctype html>${ARTEFACT_CSP_META}${page}`;
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: trick })).toBe(false);
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: `<!-- a --!><script>1</script>--><!DOCTYPE html>${ARTEFACT_CSP_META}` })).toBe(false);
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: `<!-- a -->\n${ARTEFACT_SRCDOC_PREFIX}${page}` })).toBe(false);
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: ` ${ARTEFACT_SRCDOC_PREFIX}${page}` })).toBe(false);
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: ARTEFACT_CSP_META + page })).toBe(false);
        expect(artefactFrameIsSafe({ frame_csp: ARTEFACT_FRAME_CSP, srcdoc: `<!doctype html>${ARTEFACT_CSP_META}${page}` })).toBe(false);
    });
});

describe("the HTML artefact viewer", () => {
    it("renders the checked srcdoc sandboxed and adds no message listener", async () => {
        const listen = vi.spyOn(window, "addEventListener");
        const doc = documentOf();
        const { api } = await show(doc);
        expect(api.document).toHaveBeenCalledWith("rq1-explorer", "3f2a9c1b04de");
        const frame = wrapper!.find("iframe[data-artefact-frame]");
        expect(frame.exists()).toBe(true);
        expect(frame.attributes("sandbox")).toBe("allow-scripts");
        expect(frame.attributes("referrerpolicy")).toBe("no-referrer");
        expect(frame.attributes("allow")).toBe("");
        expect(frame.attributes("src")).toBeUndefined();
        expect((frame.element as HTMLIFrameElement).srcdoc).toBe(doc.srcdoc);
        expect(listen.mock.calls.map(([type]) => type)).not.toContain("message");
    });

    it("shows an error and no frame when the policy is not the expected one", async () => {
        await show(documentOf({ frame_csp: "default-src *", srcdoc: `<meta http-equiv="Content-Security-Policy" content="default-src *"><p>x</p>` }));
        expect(wrapper!.find("iframe").exists()).toBe(false);
        expect(wrapper!.find("[data-artefact-unsafe]").exists()).toBe(true);
        await show(documentOf({ srcdoc: "<p>no policy</p>" }));
        expect(wrapper!.find("iframe").exists()).toBe(false);
    });

    it("lists the elements with their static text, and choosing one selects el:<key>", async () => {
        const { viewer } = await show(documentOf());
        const rows = wrapper!.findAll("[data-artefact-element]");
        expect(rows.map((r) => r.attributes("data-artefact-element"))).toEqual(["intro", "chart", "h2.1"]);
        expect(rows[0].find("[data-artefact-text]").text()).toBe("Precision is 0.87.");
        expect(rows[1].find("[data-artefact-script-only]").exists()).toBe(true);
        expect(rows[2].find("[data-artefact-generated]").exists()).toBe(true);
        await rows[0].find("[data-row-main]").trigger("click");
        expect(viewer.emitted("select")).toEqual([["el:intro"]]);
    });

    it("marks the cited element in focus mode and does not select from there", async () => {
        const { viewer } = await show(documentOf(), "focus", "el:chart");
        const chosen = wrapper!.find("[data-artefact-element='chart']");
        expect(chosen.attributes("aria-current")).toBe("true");
        await chosen.find("[data-row-main]").trigger("click");
        expect(viewer.emitted("select")).toBeUndefined();
    });

    it("says how many external references are blocked, and only when there are some", async () => {
        await show(documentOf());
        expect(wrapper!.find("[data-artefact-blocked]").exists()).toBe(true);
        await wrapper!.find("[data-artefact-refs-toggle]").trigger("click");
        expect(wrapper!.find("[data-artefact-refs]").text()).toContain("https://tracker.example/p.gif");
        wrapper!.unmount();
        await show(documentOf({ external_refs: [], external_ref_count: 0, blocked: null }));
        expect(wrapper!.find("[data-artefact-blocked]").exists()).toBe(false);
    });
});
