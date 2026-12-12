/**
 * Pure helpers of the project search panel: the flat row list (file rows with their match
 * rows, collapsible), the preview split around the highlighted match, and the replacement
 * preview (the in-editor find's rules: `$&`, `$1`, `$$`, `\n`/`\t` in regex mode).
 *
 * The row/preview model follows mdeo-cloud's workbench search panel (EPL-2.0, reimplemented,
 * not copied): https://github.com/mde-optimiser/mdeo-cloud
 */
import type { FileResult, SearchMatch, SearchOptions } from "./api";

export type ResultRow =
    | { kind: "file"; key: string; file: FileResult; name: string; folder: string; collapsed: boolean }
    | { kind: "match"; key: string; file: FileResult; match: SearchMatch; index: number };

export function splitPath(path: string): { name: string; folder: string } {
    const cut = path.lastIndexOf("/");
    return cut < 0 ? { name: path, folder: "" } : { name: path.slice(cut + 1), folder: path.slice(0, cut) };
}

/** File rows, each followed by its match rows unless collapsed. */
export function resultRows(files: FileResult[], collapsed: ReadonlySet<string>): ResultRow[] {
    const rows: ResultRow[] = [];
    for (const file of files) {
        const isCollapsed = collapsed.has(file.file_id);
        rows.push({ kind: "file", key: file.file_id, file, ...splitPath(file.path), collapsed: isCollapsed });
        if (isCollapsed) continue;
        file.matches.forEach((match, index) =>
            rows.push({ kind: "match", key: `${file.file_id}:${match.from}`, file, match, index }),
        );
    }
    return rows;
}

export interface PreviewParts {
    before: string;
    match: string;
    after: string;
}

const KEEP_BEFORE = 24;

/** The preview line around a match: indentation dropped, long text before it shortened. */
export function previewParts(m: SearchMatch): PreviewParts {
    let before = m.before.trimStart();
    let cut = m.cut_before;
    if (before.length > KEEP_BEFORE) {
        before = before.slice(before.length - KEEP_BEFORE);
        cut = true;
    }
    return { before: (cut ? "…" : "") + before, match: m.match, after: m.after };
}

const UNQUOTE = /\\([nrt\\])/g;

function unquote(text: string): string {
    return text.replace(UNQUOTE, (_, ch: string) => (ch === "n" ? "\n" : ch === "r" ? "\r" : ch === "t" ? "\t" : "\\"));
}

/** `$&`, `$1`…, `$$` against one regex match (longest valid group number wins). */
function expandGroups(replacement: string, groups: RegExpExecArray): string {
    return replacement.replace(/\$([$&]|\d+)/g, (whole, ref: string) => {
        if (ref === "&") return groups[0];
        if (ref === "$") return "$";
        for (let size = ref.length; size > 0; size--) {
            const n = Number(ref.slice(0, size));
            if (n > 0 && n < groups.length) return (groups[n] ?? "") + ref.slice(size);
        }
        return whole;
    });
}

/** What a match becomes (best effort for regexes: the match is re-run on its own text). */
export function replacementPreview(o: SearchOptions, matchText: string, replacement: string): string {
    if (!o.regex) return replacement;
    const text = unquote(replacement);
    try {
        const re = new RegExp(o.q, o.case ? "my" : "imy");
        const groups = re.exec(matchText);
        return groups ? expandGroups(text, groups) : text;
    } catch {
        return text;
    }
}

/** For the replace request: file id → number of matches the user saw. */
export function expectedCounts(files: FileResult[]): Record<string, number> {
    return Object.fromEntries(files.map((f) => [f.file_id, f.count]));
}
