import type { Author, Paper } from "@/types";

/** "Smith et al." / "Smith & Doe" / "Smith". */
export function authorShort(authors: Author[] | null | undefined): string {
    const names = (authors ?? []).map((a) => a.name.split(/[\s,]+/).filter(Boolean).at(-1) ?? a.name);
    if (names.length === 0) return "";
    if (names.length === 1) return names[0];
    if (names.length === 2) return `${names[0]} & ${names[1]}`;
    return `${names[0]} et al.`;
}

export function paperTitle(p: Pick<Paper, "title" | "ref">): string {
    return p.title?.trim() || p.ref;
}

/** Address an external agent can use: `<paper ref>#<item key>`. */
export function itemAddress(ref: string, key: string): string {
    return `${ref}#${key}`;
}

export async function copyText(text: string): Promise<boolean> {
    try {
        await navigator.clipboard.writeText(text);
        return true;
    } catch {
        return false;
    }
}
