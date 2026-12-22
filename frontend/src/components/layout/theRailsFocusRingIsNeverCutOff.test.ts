import { describe, expect, it } from "vitest";
import { RAIL_FOCUS, RAIL_LIST } from "./nav";

const files = import.meta.glob<string>(["./RailItem.vue", "./RailLogo.vue", "./UserMenu.vue", "../notifications/NotificationBell.vue"], {
    query: "?raw", import: "default", eager: true,
});

/** The rail's list scrolls and so clips a ring drawn around an item: left and right of it were missing. */
describe("the rail's focus ring is never cut off", () => {
    it("lies inside the item, because the list clips", () => {
        expect(RAIL_LIST).toContain("overflow-y-auto");
        expect(RAIL_FOCUS).toContain("focus-visible:ring-inset");
    });

    it.each(Object.entries(files))("%s wears it and no outer ring", (_file, source) => {
        const template = source.slice(source.indexOf("</script>"));
        expect(source).toContain("RAIL_FOCUS");
        expect(template).not.toContain("focus-visible:ring-");
    });
});
