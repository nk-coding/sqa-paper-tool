/** Small source-text helpers shared by the parser and completion (pure). */

/** Index of the brace/bracket closing the opener at `open`; honours `\` escapes, nesting and `%` comments. -1 if unbalanced. */
export function findClose(src: string, open: number, limit = src.length): number {
    const square = src[open] === "[";
    let depth = 0;
    for (let i = open + 1; i < limit; i++) {
        const c = src[i];
        if (c === "\\") {
            i++;
        } else if (c === "%") {
            const nl = src.indexOf("\n", i);
            if (nl < 0) return -1;
            i = nl;
        } else if (c === "{") {
            depth++;
        } else if (c === "}") {
            if (depth === 0) return square ? -1 : i;
            depth--;
        } else if (c === "]" && square && depth === 0) {
            return i;
        }
    }
    return -1;
}

export function skipSpace(src: string, i: number): number {
    while (i < src.length && (src[i] === " " || src[i] === "\t" || src[i] === "\n" || src[i] === "\r")) i++;
    return i;
}

/** Sorted offsets of every line start, for 1-based line lookups. */
export function lineStarts(src: string): number[] {
    const starts = [0];
    for (let i = src.indexOf("\n"); i >= 0; i = src.indexOf("\n", i + 1)) starts.push(i + 1);
    return starts;
}

/** 1-based line of `pos` given {@link lineStarts}. */
export function lineOf(starts: number[], pos: number): number {
    let lo = 0;
    let hi = starts.length - 1;
    while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (starts[mid] <= pos) lo = mid;
        else hi = mid - 1;
    }
    return lo + 1;
}

/** Text of the line containing `pos`. */
export function lineTextAt(src: string, pos: number): string {
    const start = src.lastIndexOf("\n", pos - 1) + 1;
    const nl = src.indexOf("\n", pos);
    return src.slice(start, nl < 0 ? src.length : nl);
}

/** Readable text of a short LaTeX snippet (titles, captions): strips simple markup, keeps `$…$` math. */
export function plainText(raw: string): string {
    const noComments = raw.replace(/(^|[^\\])%.*$/gm, "$1");
    return noComments
        .split(/(\$[^$]*\$)/)
        .map((part, i) => (i % 2 === 1 ? part : plainSegment(part)))
        .join("")
        .replace(/\s+/g, " ")
        .trim();
}

function plainSegment(raw: string): string {
    let s = raw.replace(/\\(label|index|color|footnote|thanks|[hv]space\*?)\{[^{}]*\}/g, "");
    // Two-argument commands whose first argument is not text (a colour, a URL): keep only the second.
    s = s.replace(/\\(textcolor|colorbox|href)(?:\[[^\]]*\])?\{[^{}]*\}/g, "");
    for (let k = 0; k < 3; k++) s = s.replace(/\\[a-zA-Z]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}/g, "$1");
    s = s.replace(/\\\\/g, " ").replace(/~/g, " ").replace(/\\([&%$#_{}])/g, "$1");
    s = s.replace(/\\[,;!:]/g, " ").replace(/\\[a-zA-Z]+\*?\s*/g, "");
    return s.replace(/[{}]/g, "");
}

/** Split a comma-separated key list `a, b ,c` into keys with their offsets inside the list. */
export function splitKeys(list: string): { key: string; from: number; to: number }[] {
    const out: { key: string; from: number; to: number }[] = [];
    let start = 0;
    for (const part of list.split(",")) {
        const lead = part.length - part.trimStart().length;
        const key = part.trim();
        if (key) out.push({ key, from: start + lead, to: start + lead + key.length });
        start += part.length + 1;
    }
    return out;
}
