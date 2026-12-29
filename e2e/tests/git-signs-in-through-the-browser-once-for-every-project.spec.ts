import { execFileSync } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import type { AddressInfo } from "node:net";
import os from "node:os";
import path from "node:path";
import { test, expect, uniq, apiProject, railItem } from "../fixtures";

/** What a git credential helper does: listens on this computer, waits for the browser to bring the answer. */
async function helper() {
    let got: (query: URLSearchParams) => void;
    const answer = new Promise<URLSearchParams>((resolve) => (got = resolve));
    const server = http.createServer((req, res) => {
        res.end("back in git");
        if (req.url?.startsWith("/?")) got(new URL(req.url, "http://127.0.0.1").searchParams);
    });
    await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
    return { answer, redirect: `http://127.0.0.1:${(server.address() as AddressInfo).port}/`, close: () => server.close() };
}

test("the setup commands, one approval in the browser, and git reaches every project", async ({ api, authedPage: page }) => {
    const projects = [await apiProject(api, uniq("Signed"), { "main.tex": "first project\n" }), await apiProject(api, uniq("Signed"), { "main.tex": "second project\n" })];
    await page.goto(`/p/${projects[0].id}/files`);
    await railItem(page, "history").click();
    const hint = page.locator("[data-git-setup]");
    await expect(hint).toBeVisible({ timeout: 60_000 });
    const config = new Map((await hint.locator("[data-copy-block]").innerText()).trim().split("\n")
        .map((line) => [line.split(" ")[3].split(".").at(-1)!, line.split(" ")[4]]));
    const app = new URL(page.url()).origin;
    const at = (key: string) => `${app}${new URL(config.get(key)!).pathname}`;

    // Hidden in this browser, also after a reload; one link still leads to the commands.
    await hint.getByRole("button", { name: "Don't show again" }).click();
    await page.reload();
    await page.locator("[data-git-setup-link]").click();
    await expect(page.getByTestId("git-access").locator("[data-copy-block]")).toBeVisible();

    const listening = await helper();
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sqa-e2e-signin-"));
    try {
        const verifier = randomBytes(48).toString("base64url");
        const query = new URLSearchParams({
            client_id: config.get("oauthClientId")!, response_type: "code", redirect_uri: listening.redirect, state: "s1",
            code_challenge: createHash("sha256").update(verifier).digest("base64url"), code_challenge_method: "S256",
        });
        await page.goto(`${at("oauthAuthURL")}?${query}`);
        await expect(page.getByTestId("authorize-git")).toContainText("180 days");
        await page.getByTestId("allow-git").click();
        const answer = await listening.answer;
        expect(answer.get("state")).toBe("s1");

        const exchanged = await fetch(at("oauthTokenURL"), {
            method: "POST",
            body: new URLSearchParams({
                grant_type: "authorization_code", client_id: config.get("oauthClientId")!, code: answer.get("code")!,
                redirect_uri: listening.redirect, code_verifier: verifier,
            }),
        });
        const { access_token } = await exchanged.json();
        for (const [i, text] of ["first project", "second project"].entries()) {
            const { clone_url } = await (await api.get(`/api/projects/${projects[i].id}/git`)).json();
            execFileSync("git", ["clone", "--quiet", clone_url.replace("://", `://oauth2:${access_token}@`), `p${i}`], {
                cwd: dir, env: { ...process.env, GIT_TERMINAL_PROMPT: "0", GIT_ASKPASS: "true" }, stdio: "pipe",
            });
            expect(fs.readFileSync(path.join(dir, `p${i}`, "main.tex"), "utf-8")).toContain(text);
        }
        await page.goto("/?settings=git");
        await expect(page.getByTestId("git-access")).toContainText("Browser sign-in");
    } finally {
        listening.close();
        fs.rmSync(dir, { recursive: true, force: true });
    }
});

test("a git sign-in that would send the login to another computer is refused", async ({ authedPage: page }) => {
    const query = new URLSearchParams({
        client_id: "sqa-paper-tool", response_type: "code", redirect_uri: "https://evil.example/", state: "s",
        code_challenge: "a".repeat(43), code_challenge_method: "S256",
    });
    await page.goto(`/authorize-git?${query}`);
    await expect(page.getByTestId("authorize-git")).toContainText("not valid for this server");
    await expect(page.getByTestId("allow-git")).toHaveCount(0);
});
