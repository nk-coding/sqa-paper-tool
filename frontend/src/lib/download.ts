/**
 * File downloads from `/api`. A plain `<a href="/api/…" download>` is a browser
 * navigation: it carries the dev cookie but never the OIDC Bearer header, so in
 * OIDC mode it gets a 401. Fetch the file instead (the auth wrapper adds the
 * token, lib/auth.ts) and hand the Blob to the browser.
 */

/** Save a Blob under `name` (object URL + a temporary `<a download>`). */
export function saveBlob(blob: Blob, name: string): void {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** GET `url` with `fetch` and save it as `name`; throws with the status on a non-2xx answer. */
export async function downloadFile(url: string, name: string): Promise<void> {
    const res = await fetch(url);
    if (!res.ok) throw new Error(res.statusText || `HTTP ${res.status}`);
    saveBlob(await res.blob(), name);
}
