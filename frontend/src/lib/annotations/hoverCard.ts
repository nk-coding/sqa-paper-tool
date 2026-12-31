/**
 * Hover cards of the annotation layer: a comment thread or a pending suggestion as Monaco hover
 * markdown, so it can be read by hovering its highlight without opening the review margin.
 * Compact and read-only: who and when, the text (a thread's first comment and its latest
 * replies, a suggestion as a word diff plus its rationale), and command links to show the item
 * in the margin, resolve a thread or accept/reject a suggestion where the user may.
 *
 * Comment, quote, replacement and rationale are user/agent text: every character markdown could
 * read is escaped, so it renders as plain text (Monaco sanitises the rendered hover on top), and
 * the hover trusts only the commands in {@link HOVER_TRUST}, never arbitrary `command:` links.
 * Pure (no Monaco, no i18n instance) so tests drive it.
 */
import { personName } from "./display";
import { clipContext, textDiff, type DiffOp } from "@/lib/text/diff";
import { mdEscape } from "./review";
import type { Comment, Person, Suggestion, Thread } from "./types";

/** Monaco command ids behind the hover links (registered once per page). */
export const HOVER_COMMANDS = {
    openThread: "sqa.thread.open",
    resolveThread: "sqa.thread.resolve",
    openSuggestion: "sqa.suggestion.open",
    accept: "sqa.suggestion.accept",
    reject: "sqa.suggestion.reject",
} as const;

/** `IMarkdownString.isTrusted` of the cards: only our own commands run from a link. */
export const HOVER_TRUST = { enabledCommands: Object.values(HOVER_COMMANDS) };

/** Characters of a comment shown in the hover (the margin has the rest). */
export const BODY_MAX = 400;
/** Replies shown below the first comment (the latest ones). */
export const REPLIES_SHOWN = 3;
/** Unchanged text around a suggestion's change keeps this many characters on each side. */
const CONTEXT_KEEP = 40;

export type Translate = (key: string, named?: Record<string, unknown>, plural?: number) => string;

export interface HoverContext {
    t: Translate;
    /** Formats a timestamp for the header (`formatShortDate` with the UI locale). */
    date: (iso: string) => string;
    /** The signed-in user (names their own bare author ids). */
    me: { id: string; name: string } | null;
}

const MORE_MD = /[~=&]/g;

/** One line of user text as markdown that renders literally. */
const literal = (line: string) => mdEscape(line).replace(MORE_MD, (c) => `\\${c}`);

/** User text as markdown that renders as plain text: escaped, line breaks kept, clipped at `max`. */
export function plainMd(text: string, max = BODY_MAX): string {
    const cut = text.length > max ? `${text.slice(0, max).trimEnd()}…` : text;
    const lines = cut.split(/\r?\n/).map((l) => literal(l.trim()));
    return lines.join("  \n").replace(/(?: {2}\n){2,}/g, "\n\n").trim();
}

const link = (label: string, command: string, id: string) =>
    `[${literal(label)}](command:${command}?${encodeURIComponent(JSON.stringify([id]))})`;

function author(p: Person | string | null, guest: string | null, ctx: HoverContext, fallback: string): string {
    if (typeof p === "string" && ctx.me && p === ctx.me.id) return ctx.me.name;
    return personName(p, guest) || fallback;
}

function header(name: string, iso: string, ctx: HoverContext, extra?: string): string {
    return [`**${literal(name)}**`, literal(ctx.date(iso)), extra].filter(Boolean).join(" · ");
}

/** Who wrote a comment, as the cards name them. */
export function commentAuthor(c: Comment, ctx: HoverContext): string {
    return author(c.author, c.guest_name, ctx, ctx.t("annotations.review.member"));
}

/** The comments of a thread a card shows (the first, then the latest replies) and how many it leaves out. */
export function shownComments(th: Thread): { shown: Comment[]; hidden: number } {
    const [first, ...replies] = th.comments;
    const latest = replies.slice(-REPLIES_SHOWN);
    return { shown: first ? [first, ...latest] : [], hidden: replies.length - latest.length };
}

function commentMd(c: Comment, ctx: HoverContext): string {
    const edited = c.edited_at ? `*${literal(ctx.t("annotations.comments.edited"))}*` : undefined;
    return `${header(commentAuthor(c, ctx), c.created_at, ctx, edited)}  \n${plainMd(c.body)}`;
}

/** Hover markdown of a comment thread: first comment, the latest replies, links. */
export function threadHoverMd(th: Thread, ctx: HoverContext, canComment: boolean): string {
    const { shown: [first, ...shown], hidden } = shownComments(th);
    const parts = first ? [commentMd(first, ctx)] : [];
    if (hidden > 0) parts.push(`*${literal(ctx.t("annotations.comments.replies", { n: hidden }, hidden))}*`);
    parts.push(...shown.map((c) => commentMd(c, ctx)));
    const links = [link(ctx.t("annotations.hoverCard.open"), HOVER_COMMANDS.openThread, th.id)];
    if (canComment && !th.resolved_at) links.push(link(ctx.t("annotations.comments.resolve"), HOVER_COMMANDS.resolveThread, th.id));
    parts.push(links.join(" · "));
    return parts.join("\n\n");
}

/** One diff part: removed text struck through, inserted text bold, whitespace outside the marks. */
function opMd(d: DiffOp): string {
    const flat = literal(d.text.replace(/\r?\n/g, " ⏎ "));
    if (d.op === "same") return flat;
    const m = /^(\s*)(.*?)(\s*)$/s.exec(flat)!;
    if (!m[2]) return flat;
    return d.op === "del" ? `${m[1]}~~${m[2]}~~${m[3]}` : `${m[1]}**${m[2]}**${m[3]}`;
}

/** What a suggestion would change, as one markdown paragraph (whitespace changes do not show in it,
 *  so a re-wrapped line is no change; long unchanged context keeps only its ends). */
export function diffMd(before: string, after: string): string {
    const ops = clipContext(textDiff(before, after, { ignoreWhitespace: true }), CONTEXT_KEEP);
    return ops.map((d, i) => (d.op === "ins" && ops[i - 1]?.op === "del" ? " " : "") + opMd(d)).join("").trim();
}

/** Hover markdown of a pending suggestion: who/when, the change, its rationale, links. */
export function suggestionHoverMd(s: Suggestion, ctx: HoverContext, canDecide: boolean): string {
    const who = s.author_kind === "agent"
        ? ctx.t("annotations.review.agent")
        : author(s.author ?? s.created_by, null, ctx, ctx.t("annotations.review.member"));
    const kind = ctx.t(s.tracked ? "trackChanges.label" : "annotations.hoverCard.suggestion");
    const parts = [header(who, s.created_at, ctx, `*${literal(kind)}*`)];
    parts.push(s.replacement_withheld ? `*${literal(ctx.t("annotations.review.withheld"))}*`
        : diffMd(s.anchor.quote, s.replacement) || `*${literal(ctx.t("annotations.hoverCard.noChange"))}*`);
    if (s.rationale) parts.push(`> ${plainMd(s.rationale, BODY_MAX).replace(/\n/g, "\n> ")}`);
    const links = [link(ctx.t("annotations.hoverCard.open"), HOVER_COMMANDS.openSuggestion, s.id)];
    if (canDecide) {
        links.unshift(link(ctx.t("annotations.review.accept"), HOVER_COMMANDS.accept, s.id),
            link(ctx.t("annotations.review.reject"), HOVER_COMMANDS.reject, s.id));
    }
    parts.push(links.join(" · "));
    return parts.join("\n\n");
}
