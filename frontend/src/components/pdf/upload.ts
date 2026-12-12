/** Upload helpers shared by the dropzone and the panel's "replace" action. */

/** A PDF by type, or — where the OS sent no type — by extension. */
export function isPdfFile(file: Pick<File, "name" | "type">): boolean {
    if (file.type) return file.type === "application/pdf" || file.type === "application/x-pdf";
    return /\.pdf$/i.test(file.name);
}

/** The file URL with a version key, so a replaced document is not served from cache. */
export function versionedUrl(url: string, version: string | null | undefined): string {
    if (!version) return url;
    return `${url}${url.includes("?") ? "&" : "?"}v=${encodeURIComponent(version)}`;
}

/** Validate a page span against the document. */
export function validPageSpan(from: number, to: number, max: number): boolean {
    return Number.isInteger(from) && Number.isInteger(to) && from >= 1 && to >= from && to <= max;
}
