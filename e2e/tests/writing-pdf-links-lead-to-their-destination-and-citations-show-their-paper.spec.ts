import type { Page } from "@playwright/test";
import { test, expect, uniq, apiProject, openProject } from "../fixtures";

// Links in the compiled manuscript (hyperref): a citation and a \ref scroll the PDF to their
// destination, a URL is a link that opens in a new tab. Compiles through the dev compiler container
// (see start-backend.sh); the machine may be busy.
test.setTimeout(300_000);

const MAIN = [
    "\\documentclass{article}",
    "\\usepackage{hyperref}",
    "\\begin{document}",
    "\\section{Intro}",
    "Quokkas follow Knuth~\\cite{knuth84}, see Section~\\ref{sec:later} and \\url{https://example.org/quokka}.",
    "\\newpage",
    "Filler on the second page.",
    "\\newpage",
    "\\section{Later}\\label{sec:later}",
    "Wombats dig long burrows.",
    "\\bibliographystyle{plain}",
    "\\bibliography{refs}",
    "\\end{document}",
    "",
].join("\n");
const REFS = "@book{knuth84,\n  title = {The TeXbook},\n  author = {Donald E. Knuth},\n  year = {1984},\n  publisher = {Addison-Wesley}\n}\n";

async function compile(page: Page) {
    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 150_000 });
}

test("links in the manuscript PDF lead to their destination and a citation shows its paper", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PdfLinks"), { "main.tex": MAIN, "refs.bib": REFS });
    await openProject(page, id, "Quokkas");
    await compile(page);
    // A second build resolves the citation and the \ref (latexmk reruns on its own; once more is harmless).
    const pane = page.getByTestId("pdf-pane");
    const pageInput = pane.getByLabel("Page number");
    const citeLink = pane.locator("[data-page='1'] [data-pdf-dest='cite.knuth84']");
    await expect(citeLink).toHaveCount(1, { timeout: 30_000 });

    // A web address: a real link into a new tab, without access to this page.
    const url = pane.locator("[data-page='1'] [data-pdf-link='url']").first();
    await expect(url).toHaveAttribute("href", "https://example.org/quokka");
    await expect(url).toHaveAttribute("target", "_blank");
    await expect(url).toHaveAttribute("rel", /noopener/);

    // \ref: to the section on page 3.
    await pane.locator("[data-page='1'] [data-pdf-dest^='section.']").first().click();
    await expect(pageInput).toHaveValue("3", { timeout: 10_000 });
    await expect(pane.locator("[data-page='3'] span", { hasText: "Wombats" }).first()).toBeInViewport();

    // Back to page 1, then the citation: to its entry in the bibliography.
    await pageInput.fill("1");
    await pageInput.press("Enter");
    await expect(citeLink).toBeInViewport();
    await citeLink.click();
    await expect(pageInput).toHaveValue("3", { timeout: 10_000 });
    await expect(pane.locator("[data-page='3'] span", { hasText: "TeXbook" }).first()).toBeInViewport();
});
