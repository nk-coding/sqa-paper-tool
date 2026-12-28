// Guard: global settings → About shows the running version and the open-source parts with their licences:
// the browser's packages from the build's file, the server's only for signed-in users (texts loaded when a
// row opens), one filter over all; where the build wrote no list it says so instead of failing.
import { createPinia, setActivePinia } from "pinia";
import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import { useAuthStore } from "@/stores/auth";
import AboutSettings from "./AboutSettings.vue";
import { packageDir, readPackage } from "../../../build/licenses";

const paths: string[] = [];
vi.mock("@/lib/api", async (orig) => ({
    ...(await orig<typeof import("@/lib/api")>()),
    request: vi.fn(async (path: string) => {
        paths.push(path);
        if (path === "/health") return { version: "1.2.3" };
        if (path === "/licenses") return [{ name: "fastapi", version: "0.1", license: "MIT", homepage: null }];
        return { text: "Text of fastapi" };
    }),
}));

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    paths.length = 0;
    vi.unstubAllGlobals();
});

async function about(opts: { signedIn: boolean; json?: boolean }) {
    const list = [{ name: "vue", version: "3.5", license: "MIT", homepage: "https://vuejs.org", text: "Text of vue" }];
    vi.stubGlobal("fetch", vi.fn(async () => (opts.json === false
        ? new Response("<!doctype html>", { headers: { "content-type": "text/html" } })
        : new Response(JSON.stringify(list), { headers: { "content-type": "application/json" } }))));
    setActivePinia(createPinia());
    if (opts.signedIn) useAuthStore().me = { id: "u1", username: "ada" } as never;
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    wrapper = mount(AboutSettings, { global: { plugins: [i18n] } });
    await flushPromises();
    return wrapper;
}

describe("settings → About", () => {
    it("shows the version, and a row opens to its licence text", async () => {
        const w = await about({ signedIn: true });
        expect(w.get("[data-about-version]").text()).toBe("1.2.3");
        await w.get('[data-license="vue"] button').trigger("click");
        expect(w.get('[data-license="vue"] [data-license-text]').text()).toBe("Text of vue");
        expect(paths).not.toContain("/licenses/fastapi");
        await w.get('[data-license="fastapi"] button').trigger("click");
        await flushPromises();
        expect(w.get('[data-license="fastapi"] [data-license-text]').text()).toBe("Text of fastapi");
    });

    it("filters all lists by name or licence", async () => {
        const w = await about({ signedIn: true });
        await w.get("input").setValue("agpl");
        expect(w.findAll("[data-license]").map((r) => r.attributes("data-license"))).toEqual(["Ghostscript"]);
    });

    it("asks for the server's packages only when signed in", async () => {
        const w = await about({ signedIn: false });
        expect(paths).toEqual(["/health"]);
        expect(w.find('[data-license="vue"]').exists()).toBe(true);
    });

    it("says when the build wrote no list", async () => {
        const w = await about({ signedIn: false, json: false });
        expect(w.find("[data-about-no-build]").exists()).toBe(true);
    });
});

describe("the build's licence list", () => {
    it("finds the package a module belongs to, the innermost one", () => {
        expect(packageDir("/app/node_modules/vue/dist/vue.js?v=1")).toBe("/app/node_modules/vue");
        expect(packageDir("/app/node_modules/a/node_modules/@b/c/x.js")).toBe("/app/node_modules/a/node_modules/@b/c");
        expect(packageDir("/app/src/main.ts")).toBeNull();
    });

    it("reads name, licence and texts from the installed package", () => {
        const vue = readPackage(`${process.cwd()}/node_modules/vue`)!;
        expect([vue.name, vue.license]).toEqual(["vue", "MIT"]);
        expect(vue.text).toContain("Permission is hereby granted");
        expect(readPackage("/nowhere")).toBeNull();
    });

    it("carries the licences of pdf.js's image decoders, which lie in a folder of their own", () => {
        const text = readPackage(`${process.cwd()}/node_modules/pdfjs-dist`)!.text;
        for (const owner of ["The PDFium Authors", "Universite catholique de Louvain"]) expect(text).toContain(owner);
    });
});
