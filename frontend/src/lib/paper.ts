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

/** The paper's page at its publisher (doi.org) or on arXiv, whichever its ref names; null without an identifier. */
export function paperUrl(p: Pick<Paper, "ref" | "doi" | "arxiv_id">): string | null {
    const path = (id: string) => id.split("/").map(encodeURIComponent).join("/");
    const [scheme, id] = [p.ref.slice(0, p.ref.indexOf(":")).toLowerCase(), p.ref.slice(p.ref.indexOf(":") + 1)];
    const doi = scheme === "doi" ? id : p.doi;
    const arxiv = scheme === "arxiv" ? id : p.arxiv_id;
    if (doi && scheme !== "arxiv") return `https://doi.org/${path(doi)}`;
    return arxiv ? `https://arxiv.org/abs/${path(arxiv)}` : null;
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
