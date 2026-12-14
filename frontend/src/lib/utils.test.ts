import { describe, expect, it } from "vitest";
import { scrollIntoContainer, scrollParent } from "./utils";

function rect(top: number, height: number, left = 0, width = 100): DOMRect {
    return { top, height, bottom: top + height, left, width, right: left + width, x: left, y: top } as DOMRect;
}

/** shell (overflow hidden) > scroller (overflow auto, 200px tall at y=100) > target */
function setup(targetTop: number, targetHeight = 20) {
    const shell = document.createElement("div");
    shell.style.overflow = "hidden";
    const scroller = document.createElement("div");
    scroller.style.overflowY = "auto";
    const target = document.createElement("span");
    scroller.appendChild(target);
    shell.appendChild(scroller);
    document.body.appendChild(shell);
    Object.defineProperty(scroller, "clientHeight", { value: 200 });
    Object.defineProperty(scroller, "clientWidth", { value: 100 });
    scroller.getBoundingClientRect = () => rect(100, 200);
    target.getBoundingClientRect = () => rect(100 + targetTop - scroller.scrollTop, targetHeight);
    return { shell, scroller, target };
}

describe("scrollIntoContainer", () => {
    it("finds the nearest vertical scroller, not a clipping shell", () => {
        const { scroller, target } = setup(0);
        expect(scrollParent(target)).toBe(scroller);
    });

    it("centres the element by scrolling only its scroller", () => {
        const { shell, scroller, target } = setup(500);
        scrollIntoContainer(target, { block: "center" });
        expect(scroller.scrollTop).toBe(500 - (200 - 20) / 2);
        expect(shell.scrollTop).toBe(0);
        expect(document.documentElement.scrollTop).toBe(0);
    });

    it("nearest leaves a visible element alone and aligns one below the fold", () => {
        const { scroller, target } = setup(50);
        scrollIntoContainer(target, { block: "nearest" });
        expect(scroller.scrollTop).toBe(0);
        const below = setup(300);
        scrollIntoContainer(below.target, { block: "nearest" });
        expect(below.scroller.scrollTop).toBe(300 - 200 + 20);
    });

    it("start aligns the element's top with an explicit container", () => {
        const { scroller, target } = setup(420);
        scrollIntoContainer(target, { container: scroller });
        expect(scroller.scrollTop).toBe(420);
    });

    it("keeps the margin between the element and the edge it is aligned to", () => {
        const start = setup(420);
        scrollIntoContainer(start.target, { margin: 12 });
        expect(start.scroller.scrollTop).toBe(408);
        const below = setup(300);
        scrollIntoContainer(below.target, { block: "nearest", margin: 12 });
        expect(below.scroller.scrollTop).toBe(300 - 200 + 20 + 12);
        const atTop = setup(5);
        scrollIntoContainer(atTop.target, { margin: 12 });
        expect(atTop.scroller.scrollTop).toBe(0);
    });
});
