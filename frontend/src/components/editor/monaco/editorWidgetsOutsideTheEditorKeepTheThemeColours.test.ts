// Guard: Monaco declares its theme colours (--vscode-menu-background, …) only on `.monaco-editor`,
// `.monaco-diff-editor` and `.monaco-component`. The context menu renders next to the editor (in the page,
// `useShadowDOM: false`; overflow widgets are fixed), so the editor's host must be a `.monaco-component`, or the
// right-click menu has no background, separators or shortcut colours.
import { describe, expect, it } from "vitest";
import source from "../CodeEditor.vue?raw";

describe("CodeEditor host", () => {
    it("carries monaco-component so the context menu inherits the theme colours", () => {
        const host = source.match(/<div ref="host" class="([^"]*)"/);
        expect(host?.[1].split(/\s+/)).toContain("monaco-component");
    });
});
