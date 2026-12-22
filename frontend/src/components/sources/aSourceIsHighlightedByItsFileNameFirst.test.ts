import { describe, expect, it } from "vitest";
import { languageFile, monacoLanguage } from "./monacoText";

const api = { languages: { getLanguages: () => [{ id: "hcl", extensions: [".tf"] }, { id: "python", extensions: [".py"] }, { id: "markdown", extensions: [".md"] }] } };

/** The stored format is the language the backend knew at upload: a `.tf` uploaded before it knew Terraform says `plaintext`. */
describe("a source is highlighted by its file name first", () => {
    it("whatever format was stored", () => {
        expect(monacoLanguage(api, "plaintext", "infra/main.tf")).toBe("hcl");
        expect(monacoLanguage(api, "python", "eval")).toBe("python");
        expect(monacoLanguage(api, "markdown")).toBe("markdown");
        expect(monacoLanguage(api, "unknown", "notes.xyz")).toBe("plaintext");
    });

    it("a project file by its path, an upload by its name, a link by its address; other kinds keep their format", () => {
        const source = { name: "Bucket", path: null, url: null };
        expect(languageFile({ ...source, kind: "code", path: "infra/main.tf" })).toBe("infra/main.tf");
        expect(languageFile({ ...source, kind: "code", name: "main.tf" })).toBe("main.tf");
        expect(languageFile({ ...source, kind: "web", url: "https://example.org/a/main.tf?raw=1#L3" })).toBe("a/main.tf");
        expect(languageFile({ ...source, kind: "web", url: "https://crates.rs" })).toBeNull();
        expect(languageFile({ ...source, kind: "note", name: "plan.py" })).toBeNull();
    });
});
