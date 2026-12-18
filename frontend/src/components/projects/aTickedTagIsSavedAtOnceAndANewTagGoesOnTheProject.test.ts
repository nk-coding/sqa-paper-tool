import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { TooltipProvider } from "reka-ui";
import { defineComponent, h } from "vue";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import type { ProjectTag } from "@/lib/projectTags";

/** The "Tags…" popover of a project row saves each tick at once; a new tag lands on the project. */
const thesis: ProjectTag = { id: "t1", name: "Thesis", colour: "blue" };
const review: ProjectTag = { id: "t2", name: "Review", colour: "green" };
const calls = vi.hoisted(() => ({ set: [] as [string, string[]][], created: [] as [string, string][] }));
vi.mock("@/lib/writing/api", () => ({
    tagsApi: {
        setForProject: async (pid: string, ids: string[]) => {
            calls.set.push([pid, ids]);
            return ids.map((id) => ({ id, name: id, colour: "grey" }));
        },
        create: async (name: string, colour: string) => {
            calls.created.push([name, colour]);
            return { id: "t9", name, colour };
        },
    },
}));

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    calls.set = [];
    calls.created = [];
});

async function open(on: ProjectTag[]) {
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const Picker = (await import("./ProjectTagsPicker.vue")).default;
    const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(Picker, { projectId: "p1", on, tags: [review, thesis] })));
    wrapper = mount(Host, { global: { plugins: [i18n] }, attachTo: document.body });
    await flushPromises();
    return wrapper;
}

describe("the tags popover of a project row", () => {
    it("saves a tick and an untick at once", async () => {
        const w = await open([thesis]);
        await w.get("[data-tag=Review] [data-slot=checkbox]").trigger("click");
        await flushPromises();
        await w.get("[data-tag=Thesis] [data-slot=checkbox]").trigger("click");
        await flushPromises();
        expect(calls.set).toEqual([["p1", ["t1", "t2"]], ["p1", []]]);
    });

    it("creates a new tag and puts it on the project", async () => {
        const w = await open([thesis]);
        await w.get("[data-testid=new-tag-form] input").setValue("Submitted");
        await w.get("[data-testid=new-tag-form]").trigger("submit");
        await flushPromises();
        expect(calls.created).toEqual([["Submitted", "grey"]]);
        expect(calls.set).toEqual([["p1", ["t1", "t9"]]]);
    });
});
