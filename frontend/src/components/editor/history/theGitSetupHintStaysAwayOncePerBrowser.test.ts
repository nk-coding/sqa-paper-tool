import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";
import { TooltipProvider } from "@/components/ui/tooltip";
import { i18n } from "@/i18n";
import { connectCommands, gitSetupCommands, signInRequest } from "@/lib/gitLogin";
import { STORAGE_KEYS } from "@/lib/storageKeys";
import GitSetupHint from "./GitSetupHint.vue";

const SETUP = {
    origin: "https://sqa.example", client_id: "sqa-paper-tool",
    authorize_url: "https://sqa.example/paper/authorize-git", token_url: "https://sqa.example/paper/api/git/signin/token",
};
vi.mock("@/lib/gitLogin", async (original) => ({
    ...(await original<typeof import("@/lib/gitLogin")>()),
    gitLoginApi: { setup: async () => SETUP },
}));

async function hint() {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/", component: { template: "<i />" } }] });
    await router.push("/?x=1");
    const w = mount({ components: { GitSetupHint, TooltipProvider }, template: "<TooltipProvider><GitSetupHint /></TooltipProvider>" },
        { global: { plugins: [router, i18n] } });
    await flushPromises();
    return w;
}

describe("the git setup hint", () => {
    beforeEach(() => {
        localStorage.clear();
        i18n.global.locale.value = "en";
    });

    it("shows the commands until it is hidden, and remembers that in this browser only", async () => {
        const first = await hint();
        expect(first.find("[data-copy-block]").text()).toBe(gitSetupCommands(SETUP));
        await first.findAll("button").find((b) => b.text() === "Don't show again")!.trigger("click");
        expect(first.find("[data-git-setup]").exists()).toBe(false);
        expect(localStorage.getItem(STORAGE_KEYS.gitSetupHidden)).toBe("true");
        first.unmount();

        const again = await hint();
        expect(again.find("[data-git-setup]").exists()).toBe(false);
        // The commands stay one click away, over the same page.
        expect(again.get("[data-git-setup-link]").attributes("href")).toBe("/?x=1&settings=git");
    });

    it("writes one plain command per line that bash, PowerShell and cmd all take, for both credential helpers", () => {
        const lines = gitSetupCommands(SETUP).split("\n");
        expect(lines).toHaveLength(5);
        for (const line of [...lines, ...connectCommands("https://sqa.example/paper/git/p.git").split("\n")]) expect(line).toMatch(/^git [\w\-. :/]+$/);
        for (const line of lines) expect(line).toMatch(/^git config --global credential\.https:\/\/sqa\.example\.oauth\w+ \S+$/);
        const keys = lines.map((l) => l.split(" ")[3].split(".oauth")[1]);
        expect(keys).toEqual(["ClientId", "AuthorizeEndpoint", "TokenEndpoint", "AuthURL", "TokenURL"]);
    });

    it("reads the helper's request from the query without guessing at missing or repeated fields", () => {
        const got = signInRequest({ client_id: "c", state: ["a", "b"], extra: "x" });
        expect(got).toEqual({ client_id: "c", response_type: "", redirect_uri: "", state: "", code_challenge: "", code_challenge_method: "" });
    });
});
