import { beforeEach, describe, expect, it, vi } from "vitest";
import { computed, defineComponent, h, ref, shallowRef } from "vue";
import { mount } from "@vue/test-utils";
import { TooltipProvider } from "reka-ui";
import { i18n } from "@/i18n";
import { countsWithCites, missingCiteKey, withoutListedCites } from "@/lib/writing/diagnostics";
import type { Build, Diagnostic } from "@/lib/writing/types";
import type { UnresolvedKey } from "@/lib/annotations/types";
import { EDITOR_SESSION } from "../shell/inject";
import ProblemsBar from "./ProblemsBar.vue";
import ProblemsPanel from "./ProblemsPanel.vue";

const warn = (message: string, file: string | null = null, line: number | null = null): Diagnostic => ({
    severity: "warning", file, line, message, source: "latex",
});

const DIAGNOSTICS = [
    warn("Cannot find citation `smith2020`.", "main.tex", 12),
    warn("No bib entry found for 'smith2020'"),
    warn("I didn't find a database entry for \"jones2019\""),
    warn("Cannot find citation `other2018`.", "main.tex", 20),
    warn("Overfull something", "main.tex", 3),
];
const BUILD = { number: 3, status: "done", diagnostics: DIAGNOSTICS, counts: { errors: 0, warnings: 5, badboxes: 0 } } as unknown as Build;
const UNRESOLVED: UnresolvedKey[] = [
    { key: "smith2020", sites: [{ path: "main.tex", line: 12 }, { path: "intro.tex", line: 4 }] },
    { key: "jones2019", sites: [{ path: "main.tex", line: 30 }] },
];

describe("unresolved citations are warnings in the Problems panel and each key shows once", () => {
    beforeEach(() => {
        i18n.global.locale.value = "en";
    });

    it("reads the key of LaTeX, BibTeX and Biber citation warnings", () => {
        expect(DIAGNOSTICS.map(missingCiteKey)).toEqual(["smith2020", "smith2020", "jones2019", "other2018", null]);
        expect(missingCiteKey(warn("I didn't find a database entry for 'b1'"))).toBe("b1");
    });

    it("drops the build's warnings of listed keys and counts each listed key as one warning", () => {
        const keys = UNRESOLVED.map((u) => u.key);
        const { shown, hidden } = withoutListedCites(DIAGNOSTICS, keys);
        expect(hidden).toBe(3);
        expect(shown.map((d) => d.message)).toEqual(["Cannot find citation `other2018`.", "Overfull something"]);
        expect(countsWithCites(BUILD, keys)).toEqual({ errors: 0, warnings: 4, badboxes: 0 });
        expect(countsWithCites(null, keys)).toEqual({ errors: 0, warnings: 2, badboxes: 0 });
    });

    function session(build: Build | null, canEdit = true) {
        const openPath = vi.fn();
        const s = {
            builds: { lastBuild: shallowRef(build) },
            problemsOpen: ref(true),
            ctx: { canEdit: computed(() => canEdit), shareToken: null, openPath },
            cites: { list: ref(UNRESOLVED), busy: ref(null), notice: ref(null), addPaper: vi.fn(), register: vi.fn() },
        };
        return { s, openPath };
    }

    function mountIn(component: object, s: object) {
        const Host = defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(component)) });
        return mount(Host, { global: { plugins: [i18n], provide: { [EDITOR_SESSION as symbol]: s } } });
    }

    it("lists each key with its sites before any build, a site opens its line, editors get the quick fix", async () => {
        const { s, openPath } = session(null);
        const w = mountIn(ProblemsPanel, s);
        const group = w.find("[data-unresolved-cites]");
        expect(group.text()).toContain("smith2020");
        expect(group.text()).toContain("intro.tex:4");
        expect(group.text()).toContain("jones2019");
        expect(w.text()).not.toContain("Nothing compiled yet.");
        await group.findAll("button").find((b) => b.text() === "intro.tex:4")!.trigger("click");
        expect(openPath).toHaveBeenCalledWith("intro.tex", { line: 4 });
        expect(group.findAll("button[aria-label='Quick fix']")).toHaveLength(2);
    });

    it("offers viewers no quick fix", () => {
        const { s } = session(null, false);
        expect(mountIn(ProblemsPanel, s).findAll("button[aria-label='Quick fix']")).toHaveLength(0);
    });

    it("shows the build's citation warnings only for keys the list does not name", () => {
        const { s } = session(BUILD);
        const w = mountIn(ProblemsPanel, s);
        const rest = w.findAll("section").filter((sec) => sec.attributes("data-unresolved-cites") === undefined);
        const text = rest.map((sec) => sec.text()).join("\n");
        expect(text).toContain("other2018");
        expect(text).not.toContain("smith2020");
        expect(text).not.toContain("jones2019");
    });

    it("counts them as warnings in the collapsed bar", () => {
        const { s } = session(BUILD);
        const w = mountIn(ProblemsBar, s);
        expect(w.find("[aria-label='Warnings (4)']").exists()).toBe(true);
    });
});
