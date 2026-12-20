import { test, expect, uniq, apiProject, signIn } from "../fixtures";
import { API_URL, WEB_URL } from "../ports";

const QUOTED = "Quokkas are small marsupials.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", QUOTED, "\\end{document}", ""].join("\n");

/**
 * ADR 6: a member mentions you in a comment → the bell in the rail shows an unread dot → the inbox row
 * opens the project with that thread's row open in the rail's Review panel, the mention a pill. A reply
 * picks a member from the @-autocomplete, and that member is notified.
 */
test("a mention rings the bell and its row opens the focused thread", async ({ api, playwright, page }) => {
    const { id } = await apiProject(api, uniq("Mentions"), { "main.tex": MAIN });
    const name = uniq("ben").toLowerCase();
    const ben = await (await api.post("/api/users", { data: { username: name, password: "ben-pass-123", role: "member", display_name: "Ben Kurz" } })).json();
    const invitation = await (await api.post(`/api/projects/${id}/invitations`, { data: { user_id: ben.id, role: "editor" } })).json();

    const benApi = await playwright.request.newContext({ baseURL: API_URL, extraHTTPHeaders: { Origin: WEB_URL } });
    try {
        expect((await benApi.post("/api/auth/login", { data: { username: name, password: "ben-pass-123" } })).ok()).toBeTruthy();
        expect((await benApi.post(`/api/invitations/${invitation.id}/accept`)).ok()).toBeTruthy();
        const files: { id: string; path: string }[] = await (await benApi.get(`/api/projects/${id}/files`)).json();
        const file = files.find((f) => f.path === "main.tex")!;
        const start = MAIN.indexOf(QUOTED);
        const made = await benApi.post(`/api/projects/${id}/threads`, {
            data: { file_id: file.id, start, end: start + QUOTED.length, body: "@e2e can you check this?" },
        });
        expect(made.ok(), await made.text()).toBeTruthy();

        await signIn(page);
        const bell = page.getByTestId("app-rail").locator("[data-rail=notifications]");
        await expect(bell.locator("[data-testid=notifications-dot]")).toBeVisible();
        await bell.click();
        const row = page.getByTestId("notifications-inbox").locator("[data-notification]").first();
        await expect(row).toContainText("Ben Kurz mentioned you");
        await row.click();

        await expect(page).toHaveURL(new RegExp(`/p/${id}/review$`));
        const card = page.locator("[data-review-panel] [data-review-item][data-expanded]");
        await expect(card).toContainText("can you check this?");
        await expect(card.locator("[data-mention=e2e]")).toBeVisible();
        await expect(page.getByTestId("project-rail").locator("[data-testid=notifications-dot]")).toHaveCount(0);

        const reply = card.getByPlaceholder("Reply");
        await reply.click();
        await reply.pressSequentially("@ben");
        await page.locator(`[data-mention-option="${name}"]`).click();
        await reply.pressSequentially("thanks, done");
        await reply.press("Enter");
        await expect(card.locator(`[data-mention="${name}"]`)).toBeVisible();

        await expect.poll(async () => (await (await benApi.get("/api/me/notifications")).json()).items.map((n: { kind: string; reason: string }) => `${n.kind}:${n.reason}`))
            .toEqual(["comment.reply:mention"]);
    } finally {
        await benApi.dispose();
    }
});
