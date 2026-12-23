import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { test, expect, uniq, apiProject, projectFileText, railItem } from "../fixtures";

function git(cwd: string, ...args: string[]): string {
    return execFileSync("git", ["-c", "user.name=E2E Pusher", "-c", "user.email=e2e@example.invalid", "-c", "init.defaultBranch=main", ...args], {
        cwd, env: { ...process.env, GIT_TERMINAL_PROMPT: "0", GIT_ASKPASS: "true" }, encoding: "utf-8", stdio: ["ignore", "pipe", "pipe"],
    });
}

function repository(dir: string, name: string, text: string): string {
    const repo = path.join(dir, name);
    fs.mkdirSync(repo);
    git(repo, "init", "--quiet");
    fs.writeFileSync(path.join(repo, "paper.tex"), `\\documentclass{article}\n\\begin{document}\n${text}\n\\end{document}\n`);
    git(repo, "add", "-A");
    git(repo, "commit", "--quiet", "-m", `History of ${name}`);
    return repo;
}

test("the history panel shows how to push an existing repository, and what a force push replaced", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Pushed"), {}, "article");
    const token = await api.post(`/api/projects/${id}/tokens`, { data: { name: uniq("git"), scopes: ["git"], expires_days: 1 } });
    expect(token.ok(), await token.text()).toBeTruthy();
    const { secret } = await token.json();
    const login = (command: string) => command.replace("://", `://e2e:${secret}@`).split(" ");

    await page.goto(`/p/${id}/files`);
    await railItem(page, "history").click();
    const hint = page.locator("[data-git-first-push]");
    await expect(hint).toBeVisible({ timeout: 60_000 });
    const command = await hint.getByRole("textbox").inputValue();
    expect(command).toMatch(/^git push .*\.git HEAD:main$/);

    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sqa-e2e-push-"));
    try {
        git(repository(dir, "first", "From my repository."), ...login(command).slice(1));
        await expect(hint).toHaveCount(0);
        await expect(page.getByText("History of first")).toBeVisible();
        expect(await projectFileText(api, id, "paper.tex")).toContain("From my repository.");

        const [, , ...rest] = login(command);
        git(repository(dir, "second", "A new beginning."), "push", "--force", ...rest);
        await expect(page.getByText("History of second")).toBeVisible();
        await expect(page.locator("[data-git-replaced]")).toContainText("State before the force push");
        expect(await projectFileText(api, id, "paper.tex")).toContain("A new beginning.");
    } finally {
        fs.rmSync(dir, { recursive: true, force: true });
    }
});
