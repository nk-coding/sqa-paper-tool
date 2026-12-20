import { beforeEach, describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import type { NavLocation } from "@/lib/navHistory";
import { useNavHistory } from "@/stores/navHistory";
import { queueQuery, queueStart } from "./useVerifyHistory";

/**
 * Back to Verify opens the claim that was selected, not the first open one: the selected item (and a
 * filter other than *To verify*) is in the route query, the queue's scroll is the history entry's view
 * state (docs/develop/navigation-history.md).
 */
const VERIFY = "/p/x/verify";
const loc = (path: string, query: Record<string, string> = {}): NavLocation => ({
    key: `${path}?${new URLSearchParams(query)}`, path, query,
});

describe("back to Verify reopens the selected claim where the queue was scrolled", () => {
    it("keeps the selected item and a non-default filter in the query", () => {
        expect(queueQuery({ x: "1" }, "c7", "open")).toEqual({ x: "1", item: "c7" });
        expect(queueQuery({ item: "c7", filter: "all" }, "c8", "rejected")).toEqual({ item: "c8", filter: "rejected" });
        expect(queueQuery({ item: "c7" }, null, "open")).toEqual({});
        expect(queueStart({ item: "c8", filter: "rejected" })).toMatchObject({ item: "c8", filter: "rejected" });
        expect(queueStart({ filter: "nonsense" })).toMatchObject({ item: null, filter: null });
    });

    it("keeps the group, the checker's status and the file in the query too, and starts from them", () => {
        const n = { scope: "g1", status: "unsupported" as const, file: "f2" };
        expect(queueQuery({}, "c7", "open", n)).toEqual({ item: "c7", scope: "g1", checker: "unsupported", file: "f2" });
        expect(queueQuery({ scope: "g1", checker: "unsupported", file: "f2" }, null, "open", { scope: "all", status: null, file: null })).toEqual({});
        expect(queueStart({ scope: "g1", checker: "unsupported", file: "f2" })).toEqual({ item: null, filter: null, scope: "g1", status: "unsupported", file: "f2" });
        expect(queueStart({ checker: "nonsense" })).toMatchObject({ scope: "all", status: null, file: null });
    });

    describe("the history entry", () => {
        let here: NavLocation;
        beforeEach(() => {
            setActivePinia(createPinia());
            useNavHistory().attach("p1", { here: () => here, restore: async (l) => void (here = l) });
        });

        it("carries the queue's scroll of the view at its path and gives it back on restore", async () => {
            const nav = useNavHistory();
            let top = 0;
            const undo = nav.provideView(VERIFY, () => ({ queueTop: top }));
            here = loc(VERIFY);
            nav.record();
            top = 840; // the user scrolled the queue and picked a claim (router.replace)
            here = loc(VERIFY, { item: "c7" });
            nav.record("replace");
            undo(); // Verify is left …
            here = loc("/p/x/files");
            nav.record();
            expect(nav.entries[0]).toMatchObject({ query: { item: "c7" }, view: { queueTop: 840 } });
            expect(nav.entries[1].view).toBeUndefined(); // … the editor's entry has no Verify state

            await nav.back();
            expect(here.query).toEqual({ item: "c7" });
            expect(nav.viewOf(VERIFY)).toEqual({ queueTop: 840 });
            expect(nav.viewOf("/p/x/files")).toBeNull();
        });

        it("leaves entries of other pages alone while the view is still mounted", () => {
            const nav = useNavHistory();
            nav.provideView(VERIFY, () => ({ queueTop: 99 }));
            here = loc("/p/x/chat"); // the route changed, Verify not yet unmounted
            nav.record();
            expect(nav.entries[0].view).toBeUndefined();
        });
    });
});
