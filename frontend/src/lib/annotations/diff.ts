/**
 * Word-level diff for suggestion previews (what is struck, what is inserted). Owner: G.
 * Longest common subsequence over whitespace-kept tokens; long texts fall back to
 * "all removed, all inserted" so a preview never costs more than {@link MAX_TOKENS}².
 */
export type DiffOp = { op: "same" | "del" | "ins"; text: string };

export const MAX_TOKENS = 400;

const tokens = (s: string) => s.match(/\s+|[^\s]+/g) ?? [];

function lcsTable(a: string[], b: string[]): number[][] {
    const t = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
    for (let i = a.length - 1; i >= 0; i--) {
        for (let j = b.length - 1; j >= 0; j--) {
            t[i][j] = a[i] === b[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
        }
    }
    return t;
}

function push(out: DiffOp[], op: DiffOp["op"], text: string) {
    const last = out[out.length - 1];
    if (last?.op === op) last.text += text;
    else out.push({ op, text });
}

export function wordDiff(before: string, after: string): DiffOp[] {
    const a = tokens(before);
    const b = tokens(after);
    const out: DiffOp[] = [];
    if (a.length > MAX_TOKENS || b.length > MAX_TOKENS) {
        if (before) out.push({ op: "del", text: before });
        if (after) out.push({ op: "ins", text: after });
        return out;
    }
    const t = lcsTable(a, b);
    let i = 0;
    let j = 0;
    while (i < a.length && j < b.length) {
        if (a[i] === b[j]) {
            push(out, "same", a[i++]);
            j++;
        } else if (t[i + 1][j] >= t[i][j + 1]) push(out, "del", a[i++]);
        else push(out, "ins", b[j++]);
    }
    while (i < a.length) push(out, "del", a[i++]);
    while (j < b.length) push(out, "ins", b[j++]);
    return out;
}
