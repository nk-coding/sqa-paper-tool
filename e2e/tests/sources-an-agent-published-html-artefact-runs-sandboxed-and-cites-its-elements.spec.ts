import type { APIRequestContext, Request } from "@playwright/test";
import { test, expect, uniq, apiProject, apiClaimOn, sourceAddress } from "../fixtures";
import { API_URL } from "../ports";

test.describe.configure({ timeout: 120_000 });

const SENTENCE = "Precision reaches 0.87 on the test split.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", SENTENCE, "\\end{document}", ""].join("\n");
/** A host nobody serves: any request to it would mean the page got out. */
const ELSEWHERE = "http://e2e-elsewhere.example";
const PAGE = `<!DOCTYPE html>
<html><head><title>RQ1 explorer</title><style>body { font: 14px sans-serif; }</style></head>
<body>
<h1 id="title">RQ1 explorer</h1>
<p id="summary">Precision is 0.87 on the test split.</p>
<p>Recall stays at 0.79.</p>
<p>Precision is 0.87 on the test split.</p>
<div style="height: 1500px"></div>
<table><tbody><tr><td>flask</td><td>81.0</td></tr></tbody></table>
<div id="live"></div>
<p id="probe">static probe text</p>
<a id="away" href="${ELSEWHERE}/landing">Leave in the frame</a>
<a id="top" href="${ELSEWHERE}/top" target="_top">Leave the app</a>
<script>
  // A paragraph the script adds first: counting paragraphs on the page would now be off by one.
  document.getElementById("summary").before(Object.assign(document.createElement("p"), { textContent: "Added by a script." }));
  document.getElementById("live").textContent = "Script ran: " + (6 * 7);
  const probe = document.getElementById("probe");
  const notes = [];
  try { parent.document.title; notes.push("parent open"); } catch (e) { notes.push("parent " + e.name); }
  try { document.cookie; notes.push("cookie open"); } catch (e) { notes.push("cookie " + e.name); }
  probe.textContent = notes.join(", ");
  fetch(${JSON.stringify(`${API_URL}/api/health`)}).then(() => (probe.textContent += ", fetch open"), () => (probe.textContent += ", fetch blocked"));
</script>
</body></html>`;

/** A project token as an agent would hold it, publishing the page through the agent REST API. */
async function publishAsAgent(api: APIRequestContext, playwright: { request: { newContext: Function } }, projectId: string): Promise<string> {
    const created = await api.post(`/api/projects/${projectId}/tokens`, { data: { name: uniq("artefact-agent"), scopes: ["read", "projects:read", "projects:write"] } });
    expect(created.ok(), `token: ${created.status()} ${await created.text()}`).toBeTruthy();
    const agent: APIRequestContext = await playwright.request.newContext({ baseURL: API_URL, extraHTTPHeaders: { Authorization: `Bearer ${(await created.json()).secret}` } });
    try {
        const res = await agent.post("/api/v1/agent/tools/publish_artefact", { data: { html: PAGE, title: "RQ1 explorer" } });
        expect(res.ok(), `publish_artefact: ${res.status()} ${await res.text()}`).toBeTruthy();
        const { source } = await res.json();
        expect(source).toMatchObject({ kind: "html", name: "RQ1 explorer" });
        return source.key;
    } finally {
        await agent.dispose();
    }
}

test("an agent's HTML artefact runs sandboxed without a way out, and its elements are cited and marked on the page", async ({ api, authedPage: page, playwright }) => {
    const { id } = await apiProject(api, uniq("Sources artefact"), { "main.tex": MAIN });
    const claimId = await apiClaimOn(api, id, "main.tex", SENTENCE);
    const key = await publishAsAgent(api, playwright, id);
    const escaped: string[] = [];
    const record = (r: Request) => r.url().startsWith(ELSEWHERE) && escaped.push(r.url());
    page.on("request", record);
    await page.route(`${ELSEWHERE}/**`, (route) => route.fulfill({ contentType: "text/html", body: "<p id=escaped>escaped</p>" }));

    const viewUrl = `/p/${id}/sources/${encodeURIComponent(key)}`;
    await page.goto(viewUrl);
    const viewer = page.locator("[data-source-viewer='html']");
    const frameEl = viewer.locator("[data-artefact-frame]");
    await expect(frameEl).toBeVisible({ timeout: 30_000 });
    // Exactly allow-scripts: no same origin, no top navigation, no popups, no forms.
    await expect(frameEl).toHaveAttribute("sandbox", "allow-scripts");
    await expect(frameEl).toHaveAttribute("referrerpolicy", "no-referrer");
    expect(await frameEl.getAttribute("src")).toBeNull();
    await expect(viewer.locator("[data-artefact-blocked]")).toContainText("2"); // the two outside links

    // The inline script ran; from its opaque origin it reaches neither the app, nor cookies, nor the network.
    const frame = page.frameLocator("[data-source-viewer='html'] [data-artefact-frame]");
    await expect(frame.locator("#live")).toHaveText("Script ran: 42");
    await expect(frame.locator("#probe")).toHaveText("parent SecurityError, cookie SecurityError, fetch blocked", { timeout: 15_000 });

    // Links inside the frame lead nowhere: the app stays, and nothing is requested from the other host.
    await frame.locator("#away").click();
    await frame.locator("#top").click({ timeout: 2_000 }).catch(() => undefined); // the frame may be blank already
    await page.waitForTimeout(1500); // a negative check: give a (wrongly) allowed navigation time to start
    expect(new URL(page.url()).pathname).toBe(viewUrl);
    expect(escaped).toEqual([]);
    await expect(frame.locator("#escaped")).toHaveCount(0);
    // Reload brings the page back.
    await viewer.locator("[data-artefact-reload]").click();
    await expect(frame.locator("#live")).toHaveText("Script ran: 42");

    // No list beside the page: clicking a passage cites it, and the page marks it.
    const marks = frame.locator("[data-sqa-marks]");
    const selected = (key: string) => expect(sourceAddress(page)).toHaveText(new RegExp(`#el:${key.replace(".", "\\.")}$`));
    await expect(viewer.locator("[data-artefact-elements]")).toHaveCount(0);
    await frame.getByText("Recall stays at 0.79.").hover();
    await expect(marks).toHaveAttribute("data-sqa-marks", "hover:p.1");
    await frame.getByText("Recall stays at 0.79.").click();
    await selected("p.1");
    await expect(marks).toHaveAttribute("data-sqa-marks", "chosen:p.1");
    // What only a script wrote is no evidence; a table row is cited from any of its cells.
    await frame.getByText("Added by a script.").click();
    await selected("p.1");
    await frame.getByText("81.0").click();
    await selected("tr.1");
    await frame.locator("#live").click();
    await selected("live");
    await expect(viewer.locator("[data-artefact-note]")).toContainText("No static text");
    await frame.locator("#summary").click();
    await expect(sourceAddress(page)).toHaveText(new RegExp(`^src:${key}@[0-9a-f]{12}#el:summary$`));
    await expect(marks).toHaveAttribute("data-sqa-marks", "chosen:summary");

    // Link to claim… attaches the element; Verify shows the artefact with that element marked.
    await page.locator("[data-source-link-claim]").click();
    await page.locator(`[data-link-claim] [data-link-claim-row="${claimId}"]`).click();
    await expect.poll(async () => {
        const claims: { id: string; evidence: { selector?: string; source_key?: string }[] }[] = await (await api.get(`/api/projects/${id}/claims`)).json();
        return claims.find((c) => c.id === claimId)!.evidence.map((e) => `${e.source_key}#${e.selector}`);
    }, { timeout: 15_000 }).toEqual([`${key}#el:summary`]);

    // Every note shown from here on is recorded: none may flash up while the frame loads.
    await page.addInitScript(() => {
        if (window !== window.top) return;
        const notes: string[] = [];
        Object.assign(window, { artefactNotes: notes });
        new MutationObserver(() => {
            const note = document.querySelector("[data-artefact-note]")?.textContent;
            if (note) notes.push(note);
        }).observe(document, { childList: true, subtree: true, characterData: true });
    });
    const notes = () => page.evaluate(() => (window as unknown as { artefactNotes: string[] }).artefactNotes);
    await page.goto(`/p/${id}/claims`);
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", claimId, { timeout: 30_000 });
    const pane = page.locator("[data-verify-source]");
    const paneFrame = page.frameLocator("[data-verify-source] [data-artefact-frame]");
    const paneMarks = paneFrame.locator("[data-sqa-marks]");
    await expect(paneMarks).toHaveAttribute("data-sqa-marks", "chosen:summary", { timeout: 30_000 });
    await expect(pane.locator("[data-artefact-frame]")).toHaveAttribute("sandbox", "allow-scripts");
    // Focus mode is read-only: clicking another element changes nothing.
    await paneFrame.locator("#title").click();
    await expect(paneMarks).toHaveAttribute("data-sqa-marks", "chosen:summary");

    expect(await notes()).toEqual([]);

    // The source view marks what claims cite also without a selection, and scrolls to a chosen element.
    await page.goto(viewUrl);
    await expect(marks).toHaveAttribute("data-sqa-marks", "cited:summary", { timeout: 30_000 });
    await page.goto(`${viewUrl}?sel=el:tr.1`);
    await expect(frame.getByText("81.0")).toBeInViewport({ timeout: 30_000 });
    await expect(marks).toHaveAttribute("data-sqa-marks", /chosen:tr\.1/);
    expect(await notes()).toEqual([]);
    // An element that stays hidden is still reported, with its text.
    await frame.locator("table").evaluate((table) => ((table as HTMLElement).style.display = "none"));
    await expect(viewer.locator("[data-artefact-note]")).toContainText("flask | 81.0", { timeout: 5_000 });
});
