/**
 * The one text diff of the UI (suggestion previews and hover cards, the git history's changed lines,
 * a web link's changed blocks). Words, LaTeX commands, single punctuation marks and whitespace are
 * the tokens; the common start and end are taken off first, so the size cap ({@link MAX_TOKENS})
 * applies only to the changed middle and a small edit in a long text stays a small diff. Shared runs
 * of at most two characters (a space, a comma, "of") between two changes are folded into them, so a
 * rewritten phrase reads as one removal and one insertion. Backend counterpart: `ydocs/service.py`
 * `diff_edits` (diff-match-patch with semantic cleanup).
 */
export type DiffOp = { op: "same" | "del" | "ins"; text: string };

export interface DiffOptions {
    /** Treat any run of whitespace as equal to any other (a re-wrapped paragraph is unchanged); the
     *  shared parts then show the newer text's whitespace. */
    ignoreWhitespace?: boolean;
    /** Cap on the changed middle's tokens per side; past it, removed then inserted as a whole. */
    maxTokens?: number;
}

export const MAX_TOKENS = 400;
const TOKEN = /\\[A-Za-z@]+|[\p{L}\p{N}_]+|\s+|[^\s\p{L}\p{N}_]/gu;
/** Longest shared run (trimmed) folded into the changes around it. */
const FOLD = 2;

export const diffTokens = (s: string): string[] => s.match(TOKEN) ?? [];

function push(out: DiffOp[], op: DiffOp["op"], text: string) {
    if (!text) return;
    const last = out[out.length - 1];
    if (last?.op === op) last.text += text;
    else out.push({ op, text });
}

/** LCS over the middle; `b`'s token is kept for a match (it differs only under ignoreWhitespace). */
function lcs(a: string[], b: string[], key: (t: string) => string, out: DiffOp[]) {
    const ka = a.map(key);
    const kb = b.map(key);
    const t = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
    for (let i = a.length - 1; i >= 0; i--) {
        for (let j = b.length - 1; j >= 0; j--) t[i][j] = ka[i] === kb[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
    }
    let i = 0;
    let j = 0;
    while (i < a.length && j < b.length) {
        if (ka[i] === kb[j]) {
            push(out, "same", b[j++]);
            i++;
        } else if (t[i + 1][j] >= t[i][j + 1]) push(out, "del", a[i++]);
        else push(out, "ins", b[j++]);
    }
    while (i < a.length) push(out, "del", a[i++]);
    while (j < b.length) push(out, "ins", b[j++]);
}

/** Short shared runs between two changes join them: one removal, one insertion per changed stretch. */
function fold(ops: DiffOp[]): DiffOp[] {
    const out: DiffOp[] = [];
    let del = "";
    let ins = "";
    const flush = () => {
        push(out, "del", del);
        push(out, "ins", ins);
        del = ins = "";
    };
    ops.forEach((d, k) => {
        const between = k > 0 && k < ops.length - 1 && (del || ins);
        if (d.op === "same" && between && d.text.trim().length <= FOLD) {
            del += d.text;
            ins += d.text;
        } else if (d.op === "same") {
            flush();
            push(out, "same", d.text);
        } else if (d.op === "del") del += d.text;
        else ins += d.text;
    });
    flush();
    return out;
}

/** What changed from `before` to `after`, word by word (see the module comment). */
export function textDiff(before: string, after: string, opts: DiffOptions = {}): DiffOp[] {
    const a = diffTokens(before);
    const b = diffTokens(after);
    const key = opts.ignoreWhitespace ? (t: string) => (/^\s/.test(t) ? " " : t) : (t: string) => t;
    let head = 0;
    while (head < a.length && head < b.length && key(a[head]) === key(b[head])) head++;
    let tail = 0;
    while (tail < a.length - head && tail < b.length - head && key(a[a.length - 1 - tail]) === key(b[b.length - 1 - tail])) tail++;
    const midA = a.slice(head, a.length - tail);
    const midB = b.slice(head, b.length - tail);
    const out: DiffOp[] = [];
    push(out, "same", b.slice(0, head).join(""));
    const max = opts.maxTokens ?? MAX_TOKENS;
    if (midA.length > max || midB.length > max) {
        push(out, "del", midA.join(""));
        push(out, "ins", midB.join(""));
    } else lcs(midA, midB, key, out);
    push(out, "same", b.slice(b.length - tail).join(""));
    return fold(out);
}

/** True when the diff changes nothing. */
export const unchanged = (ops: readonly DiffOp[]): boolean => ops.every((o) => o.op === "same");

/** Cut at a word boundary near `at` (within a few characters), else exactly there. */
function wordCut(text: string, at: number, forward: boolean): number {
    const near = forward ? text.slice(at, at + 12).search(/\s/) : text.slice(Math.max(0, at - 12), at).search(/\s\S*$/);
    if (near < 0) return at;
    return forward ? at + near : Math.max(0, at - 12) + near + 1;
}

/**
 * Long unchanged stretches keep only `keep` characters next to a change: the first one its end, the
 * last one its start, one in between both, with "…" for what is left out. A preview then shows the
 * change, not the sentence around it.
 */
export function clipContext(ops: readonly DiffOp[], keep = 40): DiffOp[] {
    return ops.map((d, k) => {
        if (d.op !== "same" || d.text.length <= keep * 2 + 3) return d;
        const first = k === 0;
        const last = k === ops.length - 1;
        if (first && last) return d;
        const start = d.text.slice(0, wordCut(d.text, keep, true));
        const end = d.text.slice(wordCut(d.text, d.text.length - keep, false));
        if (first) return { op: "same", text: `… ${end.trimStart()}` };
        if (last) return { op: "same", text: `${start.trimEnd()} …` };
        return { op: "same", text: `${start.trimEnd()} … ${end.trimStart()}` };
    });
}

/** How much two texts share, 0 to 1 (twice the shared characters over both lengths). */
export function similarity(ops: readonly DiffOp[]): number {
    let same = 0;
    let total = 0;
    for (const o of ops) {
        const n = o.text.replace(/\s/g, "").length;
        if (o.op === "same") same += 2 * n;
        total += o.op === "same" ? 2 * n : n;
    }
    return total ? same / total : 1;
}

/** Below this similarity a removed and an added line are shown whole, not word by word. */
export const PAIR_SIMILARITY = 0.4;

/**
 * Changed words inside replaced lines: in every run of removed entries followed by added ones, the
 * k-th removed and the k-th added are diffed when they are similar enough. Returns, per entry, the
 * parts it shows (a removed entry its shared and removed parts, an added one its shared and inserted
 * parts), or null where the entry is shown whole.
 */
export function pairedChanges(entries: readonly { op: "del" | "ins" | "same"; text: string }[]): (DiffOp[] | null)[] {
    const parts: (DiffOp[] | null)[] = entries.map(() => null);
    let k = 0;
    while (k < entries.length) {
        if (entries[k].op !== "del") {
            k++;
            continue;
        }
        const dels: number[] = [];
        while (k < entries.length && entries[k].op === "del") dels.push(k++);
        const inss: number[] = [];
        while (k < entries.length && entries[k].op === "ins") inss.push(k++);
        for (let n = 0; n < Math.min(dels.length, inss.length); n++) {
            const ops = textDiff(entries[dels[n]].text, entries[inss[n]].text);
            if (similarity(ops) < PAIR_SIMILARITY) continue;
            parts[dels[n]] = ops.filter((o) => o.op !== "ins");
            parts[inss[n]] = ops.filter((o) => o.op !== "del");
        }
    }
    return parts;
}
