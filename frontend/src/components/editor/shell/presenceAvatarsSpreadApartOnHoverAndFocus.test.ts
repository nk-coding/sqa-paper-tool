// Guard: the people in the project overlap as a compact stack and spread apart while the stack is
// hovered or focused (GitHub's avatar stacks), so every circle is whole; each takes keyboard focus for
// its name hint. The spread moves with the hint role's timing and not at all with reduced motion.
import { describe, expect, it } from "vitest";
import source from "./PresenceAvatars.vue?raw";

const avatar = source.slice(source.indexOf("const AVATAR"), source.indexOf('].join(" ")'));

describe("presence avatars", () => {
    it("overlap at rest and spread on hover and on focus", () => {
        expect(avatar).toContain("not-first:-ml-1.5");
        expect(avatar).toContain("group-hover/presence:not-first:ml-0.5");
        expect(avatar).toContain("group-focus-within/presence:not-first:ml-0.5");
        expect(source).toContain('class="group/presence');
    });

    it("animate the spread with a motion role and honour reduced motion", () => {
        expect(avatar).toMatch(/duration-\(--motion-hint-in\) ease-\(--motion-arrive\)/);
        expect(avatar).toContain("motion-reduce:transition-none");
    });

    it("can each be reached with the keyboard", () => {
        expect(source.match(/<span\s+tabindex="0"/g)?.length).toBe(2);
    });
});
