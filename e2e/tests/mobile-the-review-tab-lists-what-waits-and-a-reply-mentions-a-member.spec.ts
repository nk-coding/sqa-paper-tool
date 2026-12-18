import { test, expect, uniq, apiProject, apiClaimOn } from "../fixtures";
import { API_URL, WEB_URL } from "../ports";
import { INTRO, MAIN, SECOND, apiComment, onScreenKeyboard, sheet, tab } from "../mobile";

/**
 * ADR 7 §3/§5 on a phone: the Review tab lists comments and suggestions by default (claims behind
 * their own filter); a row opens the thread in a sheet, the tab bar steps aside while the keyboard is
 * up, and a reply picks a member from the @mention autocomplete (ADR 6), who is notified.
 */
test("the Review tab lists what waits, and a reply in the thread sheet mentions a member", async ({ api, playwright, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PhoneReview"), { "main.tex": MAIN });
    await apiComment(api, id, "main.tex", INTRO, "Which islands exactly?");
    await apiClaimOn(api, id, "main.tex", SECOND);
    const name = uniq("ben").toLowerCase();
    const ben = await (await api.post("/api/users", { data: { username: name, password: "ben-pass-123", role: "member", display_name: "Ben Kurz" } })).json();
    const invitation = await (await api.post(`/api/projects/${id}/invitations`, { data: { user_id: ben.id, role: "editor" } })).json();
    const benApi = await playwright.request.newContext({ baseURL: API_URL, extraHTTPHeaders: { Origin: WEB_URL } });
    try {
        expect((await benApi.post("/api/auth/login", { data: { username: name, password: "ben-pass-123" } })).ok()).toBeTruthy();
        expect((await benApi.post(`/api/invitations/${invitation.id}/accept`)).ok()).toBeTruthy();

        await page.goto(`/p/${id}`);
        await tab(page, "review").tap();
        await expect(page).toHaveURL(new RegExp(`/p/${id}/review$`));
        const filter = page.locator("[data-review-filter]");
        await expect(filter.getByRole("radio", { name: "Comments & suggestions" })).toHaveAttribute("aria-checked", "true");
        const rows = page.locator("[data-review-row]");
        await expect(rows).toHaveCount(1);
        await expect(rows.first()).toHaveAttribute("data-kind", "thread");
        await filter.getByRole("radio", { name: "Claims" }).tap();
        await expect(rows).toHaveCount(1);
        await expect(rows.first()).toHaveAttribute("data-kind", "claim");
        await filter.getByRole("radio", { name: "Comments & suggestions" }).tap();

        await rows.first().tap();
        const thread = sheet(page);
        await expect(thread.locator("[data-sheet-title]")).toHaveText("Comment · main.tex");
        await expect(thread).toContainText("Which islands exactly?");
        const reply = thread.getByPlaceholder("Reply");
        await reply.tap();
        await onScreenKeyboard(page, true);
        await expect(page.locator("[data-mobile-tabs]")).toBeHidden();
        await reply.pressSequentially("@ben");
        await page.locator(`[data-mention-option="${name}"]`).tap();
        await reply.pressSequentially("Rottnest?");
        await reply.press("Enter");
        await expect(thread.locator(`[data-mention="${name}"]`)).toBeVisible();

        await expect.poll(async () => (await (await benApi.get("/api/me/notifications")).json()).items.map((n: { reason: string }) => n.reason))
            .toEqual(["mention"]);
    } finally {
        await benApi.dispose();
    }
});
