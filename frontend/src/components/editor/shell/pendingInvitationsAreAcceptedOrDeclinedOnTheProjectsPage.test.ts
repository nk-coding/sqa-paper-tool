import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import type { MyInvitation } from "@/lib/writing/types";

/**
 * ADR 3 §11: people join a project by accepting an invitation. The projects page lists the caller's
 * pending invitations as rows (title, role pill, who invited) with accept and decline; accepting
 * tells the page to reload its project list, and nothing shows without invitations.
 */
const api = vi.hoisted(() => ({
    invitations: vi.fn(),
    acceptInvitation: vi.fn(),
    declineInvitation: vi.fn(),
}));
vi.mock("@/lib/writing/api", () => ({ projectsApi: api }));

const INVITATION: MyInvitation = {
    id: "inv-1",
    project: { id: "p-1", title: "Survey of attention", owner: { display_name: "Ada" } },
    role: "commenter",
    invited_by: "Ada Lovelace",
    created_at: "2026-12-15T10:00:00Z",
};

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    vi.clearAllMocks();
});

async function mountRows(list: MyInvitation[]) {
    api.invitations.mockResolvedValue(list);
    const component = (await import("./PendingInvitations.vue")).default;
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    wrapper = mount(component, { global: { plugins: [i18n], stubs: { TooltipButton: { template: "<button data-testid=decline @click=\"$emit('click')\" />" } } } });
    await flushPromises();
    return wrapper;
}

describe("pending invitations on the projects page", () => {
    it("show nothing when there are none", async () => {
        const rows = await mountRows([]);
        expect(rows.find("[data-testid=pending-invitations]").exists()).toBe(false);
    });

    it("are rows with the title, the role and who invited", async () => {
        const rows = await mountRows([INVITATION]);
        const text = rows.get("[data-testid=pending-invitations]").text();
        expect(text).toContain("Survey of attention");
        expect(text).toContain("Commenter");
        expect(text).toContain("Invited by Ada Lovelace");
    });

    it("accepting joins the project and asks the page to reload", async () => {
        api.acceptInvitation.mockResolvedValue({});
        const rows = await mountRows([INVITATION]);
        await rows.get("button:not([data-testid=decline])").trigger("click");
        await flushPromises();
        expect(api.acceptInvitation).toHaveBeenCalledWith("inv-1");
        expect(rows.emitted("joined")).toEqual([["p-1"]]);
        expect(rows.find("[data-testid=pending-invitations]").exists()).toBe(false);
    });

    it("declining removes the row without joining", async () => {
        api.declineInvitation.mockResolvedValue(undefined);
        const rows = await mountRows([INVITATION]);
        await rows.get("[data-testid=decline]").trigger("click");
        await flushPromises();
        expect(api.declineInvitation).toHaveBeenCalledWith("inv-1");
        expect(rows.emitted("joined")).toBeUndefined();
    });
});
