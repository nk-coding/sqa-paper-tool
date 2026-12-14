// Guard: comment threads and pending suggestions can be read by hovering their highlight while the
// review margin is closed (a Monaco markdown hover). User text renders literally and only our own
// commands are trusted; while the margin is open the hover stays away (the card is beside the text).
import { afterEach, describe, expect, it } from "vitest";
import { BODY_MAX, diffMd, HOVER_COMMANDS, HOVER_TRUST, plainMd, suggestionHoverMd, threadHoverMd, type HoverContext } from "@/lib/annotations/hoverCard";
import { reviewMargin } from "@/lib/annotations/margin";
import type { Placed } from "@/lib/annotations/ranges";
import type { Comment, Suggestion, Thread } from "@/lib/annotations/types";
import { itemHovers, withItemHovers } from "./hover";
import type { LayerDecorations } from "./decorations";

const ctx: HoverContext = {
    t: (key, named) => [key.split(".").pop(), named?.n].filter((x) => x !== undefined).join(" "),
    date: (iso) => iso.slice(0, 10),
    me: { id: "u-me", name: "Me Myself" },
};

const comment = (id: string, body: string, over: Partial<Comment> = {}): Comment => ({
    id, author: { id: "u1", display_name: "Ada" }, guest_name: null, body, created_at: "2026-12-01T10:00:00Z", edited_at: null, ...over,
});
const thread = (comments: Comment[], over: Partial<Thread> = {}): Thread =>
    ({ id: "t1", anchor: {}, created_by: null, guest_name: null, created_at: "", resolved_at: null, comments, ...over }) as unknown as Thread;
const suggestion = (over: Partial<Suggestion> = {}): Suggestion =>
    ({
        id: "s1", anchor: { quote: "the quick fox" }, replacement: "the slow fox", rationale: null, author_kind: "agent",
        chat_id: null, created_by: null, status: "pending", created_at: "2026-12-02T08:00:00Z", ...over,
    }) as unknown as Suggestion;

describe("hover card markdown", () => {
    it("shows author, date and text of the first comment and links to the margin", () => {
        const md = threadHoverMd(thread([comment("c1", "Needs a citation")]), ctx, false);
        expect(md).toContain("**Ada** · 2026\\-12\\-01");
        expect(md).toContain("Needs a citation");
        expect(md).toContain(`command:${HOVER_COMMANDS.openThread}?${encodeURIComponent('["t1"]')}`);
        expect(md).not.toContain(HOVER_COMMANDS.resolveThread);
    });
    it("offers resolve only to commenters, and shows the latest replies with a count of the rest", () => {
        const replies = [1, 2, 3, 4, 5].map((n) => comment(`r${n}`, `reply ${n}`));
        const md = threadHoverMd(thread([comment("c1", "first"), ...replies]), ctx, true);
        expect(md).toContain(HOVER_COMMANDS.resolveThread);
        expect(md).toContain("*replies 2*");
        expect(md).not.toContain("reply 2");
        expect(md).toContain("reply 3");
        expect(md).toContain("reply 5");
    });
    it("names the signed-in user for their own bare author id", () => {
        expect(threadHoverMd(thread([comment("c1", "x", { author: "u-me" })]), ctx, false)).toContain("**Me Myself**");
    });
    it("renders user text literally: no links, commands, html or markup", () => {
        const evil = "[click](command:sqa.thread.resolve?x) <img src=x> **bold** ~~gone~~\n    code\n# head";
        const md = plainMd(evil);
        expect(md).not.toMatch(/(^|[^\\])\[/);
        expect(md).not.toMatch(/(^|[^\\])</);
        expect(md).not.toMatch(/(^|[^\\])\*\*/);
        expect(md).not.toMatch(/(^|[^\\])~/);
        expect(md).toContain("  \ncode  \n\\# head");
    });
    it("clips long comments", () => {
        expect(plainMd("a".repeat(BODY_MAX + 50)).length).toBeLessThanOrEqual(BODY_MAX + 1);
    });
    it("shows a suggestion as a word diff with accept and reject for editors", () => {
        expect(diffMd("the quick fox", "the slow fox")).toBe("the ~~quick~~ **slow** fox");
        expect(diffMd("the quick brown fox", "the slow red fox")).toBe("the ~~quick brown~~ **slow red** fox");
        expect(diffMd("a b", "a b c")).toBe("a b **c**");
        const md = suggestionHoverMd(suggestion({ rationale: "tone" }), ctx, true);
        expect(md).toContain("**agent**");
        expect(md).toContain("> tone");
        expect(md).toContain(HOVER_COMMANDS.accept);
        expect(md).toContain(HOVER_COMMANDS.reject);
        expect(suggestionHoverMd(suggestion(), ctx, false)).not.toContain(HOVER_COMMANDS.accept);
    });
    it("trusts only its own commands", () => {
        expect(HOVER_TRUST.enabledCommands).toEqual(Object.values(HOVER_COMMANDS));
    });
});

describe("hover cards on the layer", () => {
    const store = { threads: [thread([comment("c1", "hello")])], suggestions: [suggestion()] } as never;
    const rights = () => ({ comment: true, decide: true });
    const placed: Placed[] = [
        { kind: "thread", id: "t1", from: 0, to: 3 },
        { kind: "claim", id: "c1", from: 4, to: 6 },
        { kind: "suggestion", id: "s1", from: 7, to: 9, replacement: "x" },
    ];
    const built = (): LayerDecorations => ({
        decorations: [0, 1, 2, 3].map(() => ({ range: { startLineNumber: 1, startColumn: 1, endLineNumber: 1, endColumn: 1 }, options: {} })),
        main: [0, 1, 2, -1],
    });
    afterEach(() => reviewMargin.setOpen(false));

    it("attach a card to thread and suggestion ranges while the margin is closed, never to claims or extras", () => {
        reviewMargin.setOpen(false);
        const out = withItemHovers(built(), placed, itemHovers(store, rights, () => ctx));
        const messages = out.decorations.map((d) => d.options.hoverMessage as { value: string; isTrusted: unknown } | undefined);
        expect(messages[0]?.value).toContain("hello");
        expect(messages[0]?.isTrusted).toBe(HOVER_TRUST);
        expect(messages[1]).toBeUndefined();
        expect(messages[2]?.value).toContain("~~quick~~ **slow**");
        expect(messages[3]).toBeUndefined();
    });
    it("stay away while the review margin is open", () => {
        reviewMargin.setOpen(true);
        const out = withItemHovers(built(), placed, itemHovers(store, rights, () => ctx));
        expect(out.decorations.every((d) => !d.options.hoverMessage)).toBe(true);
    });
});
