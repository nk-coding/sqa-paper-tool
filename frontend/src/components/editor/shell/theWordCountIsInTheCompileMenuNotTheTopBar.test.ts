// Guard: the word count is in the Compile menu, not the editor's top bar.
import { describe, expect, it } from "vitest";
import toolbar from "./EditorToolbar.vue?raw";
import compileMenu from "./CompileMenu.vue?raw";

describe("the word count", () => {
    it("is not in the top bar; the Compile menu opens it", () => {
        expect(toolbar).not.toMatch(/WordCount/);
        expect(compileMenu).toContain('data-testid="word-count-item"');
        expect(compileMenu).toContain('<WordCountDialog v-model:open="wordsOpen" />');
    });
});
