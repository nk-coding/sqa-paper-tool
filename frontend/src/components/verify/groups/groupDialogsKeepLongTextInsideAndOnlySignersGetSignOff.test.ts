import { afterEach, describe, expect, it } from "vitest";
import { defineComponent, h, nextTick } from "vue";
import { TooltipProvider } from "reka-ui";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import type { Claim, GroupProgress, ValidationGroup } from "@/lib/annotations/types";
import GroupHeaderRow from "./GroupHeaderRow.vue";
import GroupsDialog from "./GroupsDialog.vue";
import SignOffDialog from "./SignOffDialog.vue";

/**
 * The validation-group dialogs and header rows (docs/guide/verifying-claims.md#validation-groups):
 * a long blocking sentence stays inside the sign-off dialog (its one column may shrink below the
 * content, so `truncate` works); "Groups…" opens on the new group's field, never with a name selected,
 * and gives the description a many-lined field; a header row offers Sign off only to those who may,
 * the others read the state spelled out.
 */
let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    document.body.innerHTML = "";
});

const progress = (verified: number, total: number) => ({ total, verified, rejected: 1, changed: 0 }) as GroupProgress;
const group: ValidationGroup = {
    id: "g1", name: "RQ2 Correctness and readability", description: "How often generated tests compile", position: 0, created_via: "user",
    created_at: "", progress: progress(2, 7), signoff: { status: "signed", note: "", by: null, at: null }, fingerprint: "fp",
};
const LONG = "Search-based tools such as EvoSuite~\\cite{fraser2011evosuite} generate tests automatically, but their tests are often hard to read ".repeat(3);
const claim = { id: "c1", group_id: "g1", anchor: { quote: LONG }, review: { status: "rejected", state: "rejected" } } as unknown as Claim;
const vg = (canSignOff: boolean) => ({
    store: { groups: [group], api: () => ({ log: async () => [] }), change: async () => undefined, byId: () => group },
    canSignOff: { value: canSignOff }, canManage: { value: true }, canExport: { value: true },
});

function mountIn(component: unknown, props: Record<string, unknown>) {
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const Host = defineComponent(() => () => h(TooltipProvider, () => h(component as never, props)));
    wrapper = mount(Host, { global: { plugins: [i18n] }, attachTo: document.body });
    return wrapper;
}

describe("validation group dialogs", () => {
    it("keeps a long blocking sentence inside the sign-off dialog", async () => {
        mountIn(SignOffDialog, { open: true, vg: vg(true), group, claims: [claim] });
        await flushPromises();
        const dialog = document.querySelector<HTMLElement>("[data-signoff-dialog]")!;
        expect(dialog.className).toContain("grid-cols-[minmax(0,1fr)]");
        const row = dialog.querySelector("[data-signoff-blocking] button span.truncate")!;
        expect(row.className).toContain("min-w-0");
        expect(row.closest("[data-signoff-blocking]")!.className).toContain("min-w-0");
    });

    it("opens Groups… on the new group's name and describes a group in a many-lined field", async () => {
        mountIn(GroupsDialog, { open: true, vg: vg(true) });
        await flushPromises();
        await nextTick();
        expect(document.activeElement?.hasAttribute("data-group-new")).toBe(true);
        const name = document.querySelector<HTMLInputElement>("[data-group-name]")!;
        expect(name.selectionEnd! - name.selectionStart!).toBe(0);
        expect(document.querySelector("[data-group-description]")?.tagName).toBe("TEXTAREA");
    });

    it("offers Sign off on a header row only to those who may sign off", () => {
        const signer = mountIn(GroupHeaderRow, { group, ungrouped: null, count: 7, collapsed: false, canExport: true, canSignOff: true });
        expect(signer.find("[data-group-signoff]").exists()).toBe(true);
        signer.unmount();
        const reader = mountIn(GroupHeaderRow, { group, ungrouped: null, count: 7, collapsed: false, canExport: true, canSignOff: false });
        expect(reader.find("[data-group-signoff]").exists()).toBe(false);
        expect(reader.text()).toContain("Signed off");
    });
});
