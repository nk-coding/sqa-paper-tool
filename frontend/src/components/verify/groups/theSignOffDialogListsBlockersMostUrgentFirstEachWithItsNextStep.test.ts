import { afterEach, describe, expect, it } from "vitest";
import { defineComponent, h } from "vue";
import { TooltipProvider } from "reka-ui";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import type { Claim, GroupProgress, ValidationGroup } from "@/lib/annotations/types";
import SignOffDialog from "./SignOffDialog.vue";

/**
 * What blocks a group's sign-off (docs/guide/verifying-claims.md#validation-groups): the dialog lists
 * the group's claims that are not verified, most urgent first (rejected, text deleted, changed, the
 * checker disagrees, not reviewed), each with the one step that resolves it.
 */
let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    document.body.innerHTML = "";
});

const group = {
    id: "g1", name: "RQ1", description: "", position: 0, created_via: "user", created_at: "",
    progress: { total: 5, verified: 1, rejected: 1, changed: 1 } as GroupProgress,
    signoff: { status: "none", note: "", by: null, at: null }, fingerprint: "fp",
} as ValidationGroup;
const claim = (id: string, status: string, check: object | null = null) =>
    ({ id, group_id: "g1", anchor: { quote: `sentence ${id}` }, review: { status }, check }) as unknown as Claim;
const CLAIMS = [
    claim("plain", "unverified"),
    claim("doubt", "unverified", { verdict: "does_not_support", status: "done" }),
    claim("done", "verified"),
    claim("moved", "changed"),
    claim("no", "rejected"),
    claim("other", "unverified"),
].map((c, i) => (i === 5 ? ({ ...c, group_id: "g2" }) as Claim : c));

describe("the sign-off dialog lists blockers most urgent first, each with its next step", () => {
    it("orders them and says what resolves each", async () => {
        const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
        const vg = { store: { api: () => ({ log: async () => [] }) }, canSignOff: { value: true } };
        const Host = defineComponent(() => () => h(TooltipProvider, () => h(SignOffDialog, { open: true, vg: vg as never, group, claims: CLAIMS })));
        wrapper = mount(Host, { global: { plugins: [i18n] }, attachTo: document.body });
        await flushPromises();
        const rows = [...document.querySelectorAll("[data-signoff-blocking] li")];
        expect(rows.map((r) => r.querySelector(".truncate")!.textContent)).toEqual(["sentence no", "sentence moved", "sentence doubt", "sentence plain"]);
        const steps = rows.map((r) => r.querySelector("[data-signoff-next]")!.textContent);
        expect(steps[0]).toMatch(/^Rejected: fix the sentence or its evidence/);
        expect(steps[1]).toMatch(/^Changed since its review/);
        expect(steps[2]).toMatch(/^The checker disagrees/);
        expect(steps[3]).toMatch(/^Not reviewed yet/);
    });
});
