// Guard: a narrow review margin never cuts off a filter chip. Below the same container width the
// chips hide and one filter menu (all, comments, claims, suggestions with their counts) takes
// their place, so previous / next, resolved and close keep theirs.
import { describe, expect, it } from "vitest";
import source from "./MarginFilterBar.vue?raw";

/** The static `class` of the tag that carries `marker`. */
const classOf = (marker: string) => {
    const tag = source.split("<").find((t) => t.includes(marker)) ?? "";
    return tag.match(/(?:^|\s)class="([^"]*)"/)?.[1] ?? "";
};

describe("MarginFilterBar", () => {
    it("hides the chips and shows the menu at the same breakpoint", () => {
        const chips = classOf("data-margin-chips");
        const menu = classOf("data-margin-filter-menu");
        const bp = /@max-\[(\d+(?:\.\d+)?rem)\]\/marginbar:(hidden|inline-flex)/;
        expect(chips.match(bp)?.[2]).toBe("hidden");
        expect(menu.match(bp)?.[2]).toBe("inline-flex");
        expect(menu.match(bp)?.[1]).toBe(chips.match(bp)?.[1]);
        expect(chips).not.toContain("overflow-hidden");
    });

    it("keeps the menu hidden while the chips show: its bound classes set no display", () => {
        // `hidden` and `inline-flex` on one element: the stylesheet's order picks, and it picked
        // inline-flex, so the wide margin showed the chips and the menu side by side.
        const chip = source.slice(source.indexOf("const chip ="), source.indexOf("</script>"));
        expect(chip).not.toMatch(/["\s](inline-flex|flex|inline-block|block|grid)[\s"]/);
    });

    it("offers every filter in the menu", () => {
        const menu = source.slice(source.indexOf("<DropdownMenuContent"), source.indexOf("</DropdownMenuContent>"));
        expect(menu).toMatch(/@select="showAll"/);
        expect(menu).toMatch(/v-for="c in CHIPS"[^>]*@select\.prevent="toggle\(c\.kind\)"/);
    });
});
