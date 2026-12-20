import { afterEach, describe, expect, it } from "vitest";
import { nextTick } from "vue";
import { reviewMargin } from "@/lib/annotations/margin";
import { reviewScope } from "@/lib/annotations/reviewPanel";
import workbench from "../../shell/ProjectWorkbench.vue?raw";
import { fakeReviewPanel } from "./fakeReviewPanel";

/** ADR 11 §3: opening an item from the text (or a PDF mark) brings up the Review panel and its row. */
describe("Ctrl+clicking a highlight switches the side panel to Review and expands its row", () => {
    let stop = () => {};
    afterEach(() => {
        stop();
        reviewMargin.open = false;
    });

    it("opens the Review section through the shell: the side panel shows and the route goes to review", () => {
        const opener = workbench.slice(workbench.indexOf("reviewMargin.attach("), workbench.indexOf("}));", workbench.indexOf("reviewMargin.attach(")));
        expect(opener).toContain("s.sidePanel.value = true");
        expect(opener).toContain(`router.push(to("review"`);
        expect(workbench).toContain(`panelShown.value && sectionId.value === "review", (open) => (reviewMargin.open = open)`);
    });

    it("shows the focused item's kind and, in This file, opens the file of an item elsewhere beside the editor", async () => {
        const f = fakeReviewPanel({ layout: "both", active: "main", scope: "file" });
        stop = f.stop;
        reviewMargin.open = true;
        reviewMargin.filter = ["suggestion"];
        f.store.focus = { kind: "thread", id: "t-intro", nonce: 1 };
        await nextTick();
        await nextTick();
        expect(reviewMargin.filter).toContain("thread");
        expect(f.a.reveal).toHaveBeenCalledWith("thread", "t-intro", expect.objectContaining({ file_id: "intro" }), { keepFocus: true });
        expect(reviewScope.scope).toBe("file"); // the cards follow the file; the scope stays
    });

    it("leaves an item of the open file where it is (its card is already level with its line)", async () => {
        const f = fakeReviewPanel({ layout: "both", active: "main", scope: "file" });
        stop = f.stop;
        reviewMargin.open = true;
        f.store.focus = { kind: "thread", id: "t-main", nonce: 1 };
        await nextTick();
        await nextTick();
        expect(f.a.reveal).not.toHaveBeenCalled();
    });
});
