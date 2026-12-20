// Guard: Monaco's button hints (find widget, toggles) are managed hovers placed into the layout
// service's container — in the standalone editor the editor's clipping host. There they were cut off
// and laid over the buttons, which made them flicker open and shut. They go into one fixed layer on
// <body> that carries Monaco's theme variables and lets the pointer pass; the context menu renders in
// the page (not a shadow root) so monaco.css can draw it like the app's menus.
import { afterEach, describe, expect, it } from "vitest";
import setup from "./setup.ts?raw";
import { editorOptions } from "./options";
import { HINT_LAYER_CLASS, hintLayer, liftHints } from "./hintLayer";

// Read from disk: vitest hands stylesheets over empty, even as `?raw` (the app's types know no Node).
interface NodeProcess {
    cwd(): string;
    getBuiltinModule(id: "node:fs"): { readFileSync(p: string, e: "utf8"): string };
}
const node = (globalThis as unknown as { process: NodeProcess }).process;
const css = node.getBuiltinModule("node:fs").readFileSync(`${node.cwd()}/src/components/editor/monaco/monaco.css`, "utf8");

afterEach(() => document.body.replaceChildren());

describe("Monaco hint layer", () => {
    it("is one themed layer on the body, made once", () => {
        const a = hintLayer();
        expect(a.parentElement).toBe(document.body);
        expect(a.classList).toContain("monaco-component");
        expect(a.classList).toContain(HINT_LAYER_CLASS);
        expect(hintLayer()).toBe(a);
    });

    it("is where the layout service puts Monaco's hovers", () => {
        const host = document.createElement("div");
        const layout = { getContainer: (_w: Window) => host };
        liftHints(layout);
        expect(layout.getContainer(window)).toBe(hintLayer());
    });

    it("is applied to Monaco's layout service in setup", () => {
        expect(setup).toMatch(/liftHints\(StandaloneServices\.get\(ILayoutService\)/);
    });

    it("lets the pointer pass, so a hint never takes it from its button", () => {
        const rule = css.match(new RegExp(`\\.${HINT_LAYER_CLASS}\\s*\\{([^}]*)\\}`));
        expect(rule?.[1]).toMatch(/pointer-events:\s*none/);
        expect(rule?.[1]).toMatch(/position:\s*fixed/);
    });
});

describe("Monaco context menu", () => {
    it("renders in the page so the app's menu look reaches it", () => {
        expect(editorOptions("mono", false, "").useShadowDOM).toBe(false);
        expect(css).toMatch(/\.monaco-menu-container \.monaco-menu \{[^}]*var\(--popover\)/);
    });
});

describe("Monaco find and replace boxes", () => {
    it("look like the app's Input: --input border, and a --ring border with a ring on focus", () => {
        expect(css).toMatch(/\.find-widget \.monaco-inputbox \{[^}]*border: 1px solid var\(--input\)/);
        expect(css).toMatch(/\.find-widget \.monaco-inputbox\.synthetic-focus \{[^}]*border-color: var\(--ring\)[^}]*box-shadow: 0 0 0 3px/);
    });
});

