import { describe, expect, it } from "vitest";
import { defineComponent, h, ref } from "vue";
import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { TooltipProvider } from "reka-ui";
import en from "@/i18n/locales/en/editor";
import type { ShareLink } from "@/lib/writing/types";
import { EDITOR_SESSION } from "../shell/inject";
import ShareLinks from "./ShareLinks.vue";

/** ADR 3 §4: the Share panel offers edit links to the owner only, names each link's creator and offers
 *  Renew where the server says the caller may (also on an expired link), Revoke only on active ones. */
const day = 86_400_000;
const link = (over: Partial<ShareLink>): ShareLink => ({
    id: "l1", role: "viewer", label: "Reviewer", created_at: new Date().toISOString(),
    expires_at: new Date(Date.now() + 30 * day).toISOString(), revoked_at: null, last_used_at: null,
    created_by: "u1", created_by_name: "Ada Lovelace", renewable: true, ...over,
});

async function panel(role: string, links: ShareLink[]) {
    const renewed: string[] = [];
    const session = {
        ctx: { role: ref(role) },
        api: {
            shareLinks: async () => links,
            renewShareLink: async (id: string) => { renewed.push(id); return links[0]; },
            revokeShareLink: async () => undefined,
            createShareLink: async () => links[0],
        },
    };
    const i18n = createI18n({ legacy: false, locale: "en", messages: { en: { editor: en } } });
    const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(ShareLinks, { git: null })));
    const w = mount(Host, { global: { plugins: [i18n], provide: { [EDITOR_SESSION as symbol]: session } } });
    await flushPromises();
    return { w, renewed };
}

const roleOptions = (w: Awaited<ReturnType<typeof panel>>["w"]) => w.findAll("[role=radio]").map((b) => b.text());

describe("only owners are offered edit links and every link shows its creator", () => {
    it("hides the edit role from editors and says why", async () => {
        const { w } = await panel("editor", []);
        expect(roleOptions(w)).toEqual(["View", "Comment"]);
        expect(w.text()).toContain("Only the owner creates edit links.");
    });

    it("offers all three roles to the owner", async () => {
        const { w } = await panel("owner", []);
        expect(roleOptions(w)).toEqual(["View", "Comment", "Edit"]);
    });

    it("names the creator and renews an expired link", async () => {
        const expired = link({ expires_at: new Date(Date.now() - day).toISOString() });
        const { w, renewed } = await panel("editor", [expired]);
        expect(w.text()).toContain("by Ada Lovelace");
        expect(w.text()).toContain("Expired");
        const buttons = w.findAll("button").filter((b) => b.text() === "Renew");
        expect(buttons).toHaveLength(1);
        await buttons[0]!.trigger("click");
        await flushPromises();
        expect(renewed).toEqual(["l1"]);
    });

    it("offers no renew where the server says the caller may not", async () => {
        const { w } = await panel("editor", [link({ renewable: false, created_by_name: null, created_by: null })]);
        expect(w.findAll("button").some((b) => b.text() === "Renew")).toBe(false);
        expect(w.text()).toContain("by a former member");
        expect(w.findAll("button").some((b) => b.text() === "Revoke")).toBe(true);
    });
});
