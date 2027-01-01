// Guard: no preview is compiled before someone switches it on; then one request per burst of changes,
// an answer overtaken by a newer request is dropped, a preview without a PDF leaves the last one on
// screen, and switching off forgets it.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { effectScope, nextTick, ref, type EffectScope } from "vue";
import type { SuggestionPreview } from "@/lib/suggestionPreview";
import { REFRESH_AFTER_MS, useSuggestionPreview } from "./useSuggestionPreview";

const answer = (id: string, pdf = true) => ({ id, pdf_url: pdf ? id : null, changes: [], skipped: [], errors: [], anchors: {}, texts: {} }) as unknown as SuggestionPreview;
let scope: EffectScope;
beforeEach(() => {
    vi.useFakeTimers();
    scope = effectScope();
});
afterEach(() => {
    scope.stop();
    vi.useRealTimers();
});

function setup(make: (target: string) => Promise<SuggestionPreview>) {
    const suggestions = ref([{ id: "s", replacement: "x" }]);
    const build = ref<number | null>(1);
    const target = ref("main.tex");
    const p = scope.run(() => useSuggestionPreview({ make, target, build: () => build.value, suggestions: () => suggestions.value }))!;
    return { p, suggestions, build, target };
}

describe("the preview with suggestions", () => {
    it("asks only while it is on, once per burst", async () => {
        const make = vi.fn(async () => answer(`p${make.mock.calls.length}`));
        const { p, suggestions, build } = setup(make);
        suggestions.value = [];
        await vi.advanceTimersByTimeAsync(REFRESH_AFTER_MS * 2);
        expect(make).not.toHaveBeenCalled();
        p.on.value = true;
        await vi.advanceTimersByTimeAsync(0);
        expect(p.shown.value?.id).toBe("p1");
        suggestions.value = [{ id: "s", replacement: "y" }];
        await nextTick();
        build.value = 2;
        await vi.advanceTimersByTimeAsync(REFRESH_AFTER_MS);
        expect(make).toHaveBeenCalledTimes(2);
        p.on.value = false;
        await nextTick();
        expect(p.shown.value).toBeNull();
    });

    it("drops an overtaken answer and keeps the last PDF when the next has none", async () => {
        const waiting: ((p: SuggestionPreview) => void)[] = [];
        const { p, target } = setup(() => new Promise((done) => waiting.push(done)));
        p.on.value = true;
        await nextTick();
        target.value = "short.tex";
        await nextTick();
        waiting[1](answer("new"));
        waiting[0](answer("old"));
        await vi.advanceTimersByTimeAsync(0);
        expect(p.shown.value?.id).toBe("new");
        expect(p.loading.value).toBe(false);
    });

    it("shows the last PDF beside the error of a preview that has none", async () => {
        const answers = [answer("good"), answer("broken", false)];
        const { p, suggestions } = setup(async () => answers.shift()!);
        p.on.value = true;
        await vi.advanceTimersByTimeAsync(0);
        suggestions.value = [{ id: "s", replacement: "\\broken" }];
        await nextTick();
        await vi.advanceTimersByTimeAsync(REFRESH_AFTER_MS);
        expect([p.latest.value?.id, p.shown.value?.id]).toEqual(["broken", "good"]);
    });
});
