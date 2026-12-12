/** Unified diff text → classified lines for display (pure). */
export type DiffLineKind = "add" | "del" | "hunk" | "meta" | "ctx";

export interface DiffLine {
    kind: DiffLineKind;
    text: string;
    /** Line numbers in the old / new file (context, deletions / additions). */
    oldNo: number | null;
    newNo: number | null;
}

const HUNK = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;
const META = /^(diff --git|index |--- |\+\+\+ |new file|deleted file|similarity|rename |old mode|new mode|Binary files|\\ No newline)/;

export function diffLines(diff: string): DiffLine[] {
    const out: DiffLine[] = [];
    let oldNo = 0;
    let newNo = 0;
    let inHunk = false;
    for (const text of diff.replace(/\n$/, "").split("\n")) {
        const hunk = text.match(HUNK);
        if (hunk) {
            oldNo = Number(hunk[1]);
            newNo = Number(hunk[2]);
            inHunk = true;
            out.push({ kind: "hunk", text, oldNo: null, newNo: null });
        } else if (!inHunk || META.test(text)) {
            if (text.startsWith("diff --git")) inHunk = false;
            out.push({ kind: "meta", text, oldNo: null, newNo: null });
        } else if (text.startsWith("+")) {
            out.push({ kind: "add", text: text.slice(1), oldNo: null, newNo: newNo++ });
        } else if (text.startsWith("-")) {
            out.push({ kind: "del", text: text.slice(1), oldNo: oldNo++, newNo: null });
        } else {
            out.push({ kind: "ctx", text: text.slice(1), oldNo: oldNo++, newNo: newNo++ });
        }
    }
    return out;
}
