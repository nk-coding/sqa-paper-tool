// Guard (docs/develop/pdf-window.md): while the project's PDF window is open, an editor tab gives the
// PDF pane's space to the editor; it takes the PDF back when the window says goodbye (after a short
// grace, so a reload does not flicker), when it is silent for too long (a crash), or at once when
// somebody asks to show the PDF here again — and a window dismissed that way is not taken back by
// a late heartbeat.
import { describe, expect, it } from "vitest";
import { ALIVE_HIDDEN_MS, ALIVE_MS, GOODBYE_GRACE_MS, OPENING_MS, WindowsSeen, isPdfWindowMessage } from "./pdfWindow";

const hello = (id: string, hidden = false, page: number | null = null) => ({ type: "window" as const, id, hidden, page });
const bye = (id: string, page: number | null = null, now = false) => ({ type: "window-gone" as const, id, page, now });

describe("an editor tab's view of the PDF window", () => {
    it("gives way while a window is being opened, and takes the PDF back if it never says hello", () => {
        const seen = new WindowsSeen();
        expect(seen.open(0)).toBe(false);
        seen.opening(0);
        expect(seen.open(OPENING_MS - 1)).toBe(true);
        expect(seen.open(OPENING_MS)).toBe(false);
    });

    it("counts a window as open while it says hello, and as closed once it is silent", () => {
        const seen = new WindowsSeen();
        expect(seen.receive(hello("w"), 0)).toBe(true); // new: it hears our hello and mark
        expect(seen.receive(hello("w"), 2000)).toBe(false);
        expect(seen.open(2000 + ALIVE_MS - 1)).toBe(true);
        expect(seen.open(2000 + ALIVE_MS)).toBe(false);
    });

    it("waits longer for a hidden window, whose timers the browser throttles", () => {
        const seen = new WindowsSeen();
        seen.receive(hello("w", true), 0);
        expect(seen.open(ALIVE_MS + 1)).toBe(true);
        expect(seen.open(ALIVE_HIDDEN_MS)).toBe(false);
    });

    it("takes the PDF back shortly after a goodbye, and keeps it away when the reloaded window says hello", () => {
        const seen = new WindowsSeen();
        seen.receive(hello("w1"), 0);
        seen.receive(bye("w1", 7), 100);
        expect(seen.open(100 + GOODBYE_GRACE_MS - 1)).toBe(true);
        expect(seen.lastPage).toBe(7);
        seen.receive(hello("w2"), 600);
        expect(seen.open(100 + GOODBYE_GRACE_MS + 1)).toBe(true);
        seen.receive(bye("w2"), 1000);
        expect(seen.open(1000 + GOODBYE_GRACE_MS)).toBe(false);
    });

    it("takes the PDF back at once when the window asks for it", () => {
        const seen = new WindowsSeen();
        seen.receive(hello("w"), 0);
        seen.receive(bye("w", 3, true), 10);
        expect(seen.open(10)).toBe(false);
        expect(seen.receive(hello("w"), 20)).toBe(false);
        expect(seen.open(20)).toBe(false);
    });

    it("knows the page the window's reader was on last, for the pane that takes the PDF back", () => {
        const seen = new WindowsSeen();
        seen.receive(hello("w", false, 4), 0);
        seen.receive(hello("w", false, 9), 10);
        seen.dismissAll(20);
        expect(seen.lastPage).toBe(9);
    });

    it("forgets every window on 'show here again', here or in another editor tab, despite late heartbeats", () => {
        const here = new WindowsSeen();
        const other = new WindowsSeen();
        for (const s of [here, other]) s.receive(hello("w"), 0);
        here.dismissAll(5);
        other.receive({ type: "close" }, 5);
        for (const s of [here, other]) {
            expect(s.open(5)).toBe(false);
            s.receive(hello("w"), 2000);
            expect(s.open(2000)).toBe(false);
        }
        // A window opened afterwards counts again.
        here.receive(hello("w-new"), 3000);
        expect(here.open(3000)).toBe(true);
    });

    it("listens only to the protocol's own messages", () => {
        expect(isPdfWindowMessage(hello("w"))).toBe(true);
        expect(isPdfWindowMessage({ type: "something-else" })).toBe(false);
        expect(isPdfWindowMessage("window")).toBe(false);
        expect(isPdfWindowMessage(null)).toBe(false);
    });
});
