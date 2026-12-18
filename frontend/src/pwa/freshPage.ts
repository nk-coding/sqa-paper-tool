/**
 * How the service worker answers a page load (a navigation): the server's `index.html` first, so a
 * new deploy is what the page loads, never a cached old version that would have to ask for a
 * reload. The precached copy answers only when the server cannot: offline, or a 5xx while it
 * restarts. Everything `index.html` loads has a content hash in its name and stays cache-first
 * (`src/sw/sw.ts`). nginx sends `index.html` with `no-cache`, so an unchanged page costs a 304.
 */
export async function freshPage(
    request: Request,
    fetchPage: (request: Request) => Promise<Response>,
    cachedPage: () => Promise<Response | undefined>,
): Promise<Response> {
    let response: Response;
    try {
        response = await fetchPage(request);
    } catch (err) {
        const cached = await cachedPage();
        if (cached) return cached;
        throw err;
    }
    if (response.status < 500) return response;
    return (await cachedPage()) ?? response;
}
