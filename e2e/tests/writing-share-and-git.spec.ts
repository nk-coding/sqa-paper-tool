import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { Browser, Page } from "@playwright/test";
import {
    test, expect, uniq, apiProject, projectFileText, editorText, expectEditorText, editorPane, cursorToLineEnd, openProject, waitForEditor, railItem,
} from "../fixtures";

const MAIN = "\\documentclass{article}\n\\begin{document}\nOwner text stays.\n\\end{document}\n";

test.setTimeout(120_000);

/** Creates a share link in the rail's Share & members panel; returns its URL and `git clone` URL (shown once). */
async function createShareLink(page: Page, kind: "View" | "Edit", label: string): Promise<{ url: string; clone: string }> {
    const panel = page.getByTestId("side-panel");
    if (!(await panel.locator("[data-panel='share']").isVisible().catch(() => false))) await railItem(page, "share").click();
    await expect(panel.getByRole("heading", { name: "Share & members" })).toBeVisible();
    await panel.getByRole("radio", { name: kind, exact: true }).click();
    await panel.getByPlaceholder("Label (who gets it?)").fill(label);
    await panel.getByRole("button", { name: "Create link" }).click();
    // The list shows the new link once it exists; only then does the "shown once" field hold its URL.
    await expect(panel.getByText(label)).toBeVisible();
    const url = await panel.getByRole("textbox", { name: "Link", exact: true }).inputValue();
    const clone = await panel.getByRole("textbox", { name: "Git clone with this link" }).inputValue();
    return { url, clone: clone.replace(/^git clone /, "") };
}

/** Opens a share link as a guest (fresh context, no session) and names the guest. */
async function openAsGuest(browser: Browser, url: string, name: string): Promise<Page> {
    const context = await browser.newContext({ locale: "en-US" });
    await context.addInitScript(() => localStorage.setItem("sqa-papers-language", "en"));
    const guest = await context.newPage();
    await guest.goto(url);
    await guest.getByPlaceholder("Your name").fill(name);
    await guest.getByRole("button", { name: "Continue" }).click();
    await waitForEditor(guest, "Owner text stays.");
    return guest;
}

function git(cwd: string, ...args: string[]): string {
    return execFileSync("git", ["-c", "user.name=E2E Pusher", "-c", "user.email=e2e@example.invalid", ...args], {
        cwd,
        env: { ...process.env, GIT_TERMINAL_PROMPT: "0", GIT_ASKPASS: "true" },
        encoding: "utf-8",
        stdio: ["ignore", "pipe", "pipe"],
    });
}

test("share links give guests read-only or editing access, and git follows the live text both ways", async ({ api, browser, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Shared"), { "main.tex": MAIN });
    await openProject(page, id, "Owner text stays.");

    // View link: the guest sees the text but cannot change it.
    const view = await createShareLink(page, "View", uniq("viewer"));
    const viewer = await openAsGuest(browser, view.url, "Vera Viewer");
    await expect(viewer.getByText("Viewer", { exact: true })).toBeVisible();
    // Guests get the reduced rail: no chat, history, share or settings.
    await expect(railItem(viewer, "files")).toBeVisible();
    for (const s of ["chat", "history", "share", "settings"]) await expect(railItem(viewer, s)).toHaveCount(0);
    await cursorToLineEnd(viewer, "Owner text stays.");
    await expect(editorPane(viewer)).toHaveAttribute("data-readonly", "true");
    await viewer.keyboard.type(" VIEWER-WAS-HERE");
    await viewer.waitForTimeout(1500); // a negative check: give a (wrongly) sent edit time to arrive
    expect(await editorText(viewer)).not.toContain("VIEWER-WAS-HERE");
    expect(await projectFileText(api, id, "main.tex")).not.toContain("VIEWER-WAS-HERE");
    await viewer.context().close();

    // Edit link: the guest's typing is saved and reaches the owner.
    const edit = await createShareLink(page, "Edit", uniq("editor"));
    const editor = await openAsGuest(browser, edit.url, "Eddie Editor");
    await cursorToLineEnd(editor, "Owner text stays.");
    await editor.keyboard.type(" Guest edit arrives.");
    await expect.poll(() => projectFileText(api, id, "main.tex"), { timeout: 15_000 }).toContain("Guest edit arrives.");
    await expectEditorText(page, "Guest edit arrives.");

    // git clone through the share link's URL carries the live text.
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sqa-e2e-git-"));
    try {
        git(dir, "clone", "--quiet", edit.clone, "repo");
        const repo = path.join(dir, "repo");
        const cloned = fs.readFileSync(path.join(repo, "main.tex"), "utf-8");
        expect(cloned).toContain("Owner text stays. Guest edit arrives.");

        // A pushed change appears in the open editors.
        fs.writeFileSync(path.join(repo, "main.tex"), cloned.replace("\\end{document}", "Pushed from git.\n\\end{document}"));
        git(repo, "commit", "--quiet", "-am", "Add a line from git");
        git(repo, "push", "--quiet", "origin", "HEAD:main");
        await expectEditorText(page, "Pushed from git.", 20_000);
        await expectEditorText(editor, "Pushed from git.");
        await expect.poll(() => projectFileText(api, id, "main.tex")).toContain("Pushed from git.");
    } finally {
        fs.rmSync(dir, { recursive: true, force: true });
        await editor.context().close();
    }
});
