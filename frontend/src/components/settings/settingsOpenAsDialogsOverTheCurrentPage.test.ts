import { describe, expect, it } from "vitest";
import { router } from "@/router";
import { projectSettingsLink, sectionOf, withDialog, PROJECT_SETTINGS_SECTIONS, SETTINGS_SECTIONS } from "./dialogQuery";

/** Where a path ends up after redirects, without the auth guard (path + query only). */
function redirected(path: string): { path: string; query: Record<string, unknown> } {
    const record = router.resolve(path).matched.at(-1)!;
    const redirect = record.redirect as (to: ReturnType<typeof router.resolve>) => Parameters<typeof router.resolve>[0];
    const target = router.resolve(redirect(router.resolve(path)));
    return { path: target.path, query: { ...target.query } };
}

describe("settings open as dialogs over the current page", () => {
    it("sends the old settings page to the page shown with the dialog open", () => {
        expect(redirected("/settings")).toEqual({ path: "/", query: { settings: "account" } });
        expect(redirected("/settings/tokens")).toEqual({ path: "/", query: { settings: "tokens" } });
    });

    it("sends the old project settings page to the project with its dialog open", () => {
        expect(redirected("/p/p1/settings")).toEqual({ path: "/p/p1", query: { projectSettings: "general" } });
        expect(redirected("/p/p1/settings/tokens?x=1")).toEqual({ path: "/p/p1", query: { x: "1", projectSettings: "tokens" } });
    });

    it("links a token's project with its settings at the tokens", () => {
        expect(router.resolve(projectSettingsLink("p1", "tokens")).fullPath).toBe("/p/p1?projectSettings=tokens");
    });

    it("keeps the rest of the query when opening or closing a dialog", () => {
        expect(withDialog({ a: "1" }, "settings", "appearance")).toEqual({ a: "1", settings: "appearance" });
        expect(withDialog({ a: "1", settings: "account" }, "settings", null)).toEqual({ a: "1" });
    });

    it("falls back to the first section for an empty or unknown one", () => {
        expect(sectionOf("tokens", SETTINGS_SECTIONS)).toBe("tokens");
        expect(sectionOf("", SETTINGS_SECTIONS)).toBe("account");
        expect(sectionOf(["danger"], PROJECT_SETTINGS_SECTIONS)).toBe("danger");
        expect(sectionOf("nope", PROJECT_SETTINGS_SECTIONS)).toBe("general");
    });
});
