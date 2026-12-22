import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { paperUrl } from "@/lib/paper";
import MetaParts from "./MetaParts.vue";

/** The identifier in the paper reader's head leads to the paper at its publisher or on arXiv, in a new
 *  tab: the way to a PDF the project does not have yet. */
const view = import.meta.glob<string>("/src/views/project/RelatedPaperView.vue", { query: "?raw", import: "default", eager: true })["/src/views/project/RelatedPaperView.vue"];

describe("a paper's identifier", () => {
    it("leads to the page its ref names", () => {
        expect(paperUrl({ ref: "doi:10.1145/3377811.3380330", doi: "10.1145/3377811.3380330", arxiv_id: "2001.00001" })).toBe("https://doi.org/10.1145/3377811.3380330");
        expect(paperUrl({ ref: "arxiv:2401.01234", doi: "10.1/x", arxiv_id: "2401.01234" })).toBe("https://arxiv.org/abs/2401.01234");
        expect(paperUrl({ ref: "arxiv:hep-th/9901001", doi: null, arxiv_id: null })).toBe("https://arxiv.org/abs/hep-th/9901001");
        expect(paperUrl({ ref: "sqa:ab12", doi: "10.1/x", arxiv_id: null })).toBe("https://doi.org/10.1/x");
        expect(paperUrl({ ref: "sqa:ab12", doi: null, arxiv_id: null })).toBeNull();
    });

    it("keeps a DOI's odd characters in the path", () => {
        expect(paperUrl({ ref: "doi:10.1002/(sici)1<1::aid#2>3.0", doi: null, arxiv_id: null })).toBe("https://doi.org/10.1002/(sici)1%3C1%3A%3Aaid%232%3E3.0");
    });

    it("is a new-tab link in the meta line, plain text without a page", () => {
        const w = mount(MetaParts, { props: { parts: [{ text: 2024 }, { text: "doi:10.1/x", mono: true, href: "https://doi.org/10.1/x" }, { text: "sqa:1", href: null }] } });
        const links = w.findAll("a");
        expect(links).toHaveLength(1);
        expect(links[0].attributes()).toMatchObject({ href: "https://doi.org/10.1/x", target: "_blank", rel: "noopener noreferrer" });
        expect(w.text()).toContain("sqa:1");
        expect(view).toMatch(/text: paper\.ref, mono: true, href: paperUrl\(paper\)/);
    });
});
